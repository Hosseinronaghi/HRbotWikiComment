"""One locked UTC cycle for tasks 4, 5 and 6, then verified source cleanup."""
import argparse
from urllib.parse import quote
from publication import AWARD_PAGE, SOURCE
from release import encoded, verify_copies
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import subprocess
import sys

from publish import OUT, ROOT, live_plan, snapshot
from publication import read, require
from release import apply, save_plan, write
from task4_runner import bodies
from verified_move import select
from archive_requests import requests_for
from wiki_client import Wiki


def due(day, anchor, last):
    return day >= anchor and day > last


def retry_slot(root, now, last):
    first = int((root/"first-slot").read_text())
    recorded, phase, *_ = (root/"cycle-status.txt").read_text().split()
    slot = int(recorded)
    require(phase == "FAILED" and slot >= first and (slot-first) % 86400 == 0
            and slot//86400 > last and slot <= now < slot+86400,
            "No current failed slot to retry")
    return slot


def check_creation(rights, task, changes):
    right = "createtalk" if task == "5" else "createpage"
    for page in changes:
        if not page["before"]["rev"] and right not in rights:
            raise PermissionError(f"Task {task} requires {right} for {page['title']}. "
                                  "Check HRBot BotPassword grant createeditmovepage.")


def cycle(wiki, publish, tasks="456"):
    require(tasks in ("4", "5", "6", "45", "46", "56", "456"), "Invalid task set")
    sealed = read(OUT/"complete.json")
    plans = {}
    report = dict(tasks={}, awards=0, discussions=0, items=[])
    manual = requests_for(wiki) if "5" in tasks else {}
    candidates = list(select(OUT, awards="4" in tasks, discussions="5" in tasks, wiki=wiki, manual=manual)) if tasks != "6" else []
    selected = {r["fingerprint"] for r in candidates}
    requested = {k: v for k, v in manual.items() if k in selected}
    print("Manual requests matched:", len(requested), flush=True)
    for task in tasks:
        plan = live_plan(wiki, OUT, task, selected if task == "5" else [])
        if task == "5":
            blocked = selected.intersection(plan["skipped"])
            if blocked:
                print("Keeping source sections with unverified copies:", len(blocked), flush=True)
                candidates = [r for r in candidates if r["fingerprint"] not in blocked]
                requested = {k:v for k,v in requested.items() if k not in blocked}
        check_creation(wiki.rights, task, plan["changes"])
        if task == "4":
            for page in plan["changes"]:
                require(not (bodies(page["before"]["text"]) - bodies(page["text"])),
                        "Previous award missing")
        key = save_plan(ROOT, plan)
        print("Task", task, "changes", len(plan["changes"]), "skipped",
              len(plan["skipped"]), ROOT/key/"preview.diff", flush=True)
        plans[task] = key
        report["tasks"][task] = dict(plan=key, planned=len(plan["changes"]), skipped=len(plan["skipped"]))
    print("Source candidates:", len(candidates), flush=True)
    for row in candidates:
        print(row["category"], row["title"], row["fingerprint"])
    require(snapshot(OUT) == sealed, "Snapshot changed")
    report["candidates"] = len(candidates)
    report["matched"] = len(requested)
    if not publish:
        print("PREVIEW ONLY")
        return report
    for task, key in plans.items():
        changed, pending = apply(wiki, ROOT, key, task, 0)
        print("Task", task, "edits", changed, "pending", pending, flush=True)
        require(pending == 0, "Incomplete publication")
        report["tasks"][task].update(edits=changed, pending=pending)
    if tasks == "6":
        return report
    plan = live_plan(wiki, OUT, "organize", [r["fingerprint"] for r in candidates])
    require(snapshot(OUT) == sealed, "Snapshot changed before removal")
    if plan["changes"]:
        key = save_plan(ROOT, plan)
        print("Source backup and diff:", ROOT/key, flush=True)
        if requested:
            active = requests_for(wiki)
            require(all(active.get(k) == v for k, v in requested.items()), "Request cancelled. Replan")
        changed, pending = apply(wiki, ROOT, key, "organize")
        require(pending == 0, "Incomplete transfer")
        print("Source edits:", changed, flush=True)
        page, = plan["changes"]
        source = wiki.read(SOURCE)
        require(source["text"] == page["text"], "Source changed after transfer")
        verify_copies(wiki, page["checks"])
        report["revision"] = source["rev"]
        titles = {r["fingerprint"]: r["title"] for r in candidates}
        for dest, copies in page["checks"].items():
            report["awards" if dest == AWARD_PAGE else "discussions"] += len(copies)
            for fingerprint in copies:
                report["items"].append(dict(title=titles[fingerprint], destination=dest,
                    url="https://fa.wikipedia.org/wiki/"+quote(dest.replace(" ", "_"), safe="/:")))
        require(len(report["items"]) == len(candidates), "Incomplete transfer report")
        # Only acknowledge requests verified after the source edit, never a preview.
        if requested:
            receipts = ROOT/"archive-receipts.json"
            previous = read(receipts) if receipts.exists() else {}
            completed = {k:v for k,v in previous.items() if k in manual and manual[k] == v["at"]}
            for copies in page["checks"].values():
                for key in copies:
                    if key in requested:
                        completed[key] = dict(at=requested[key], revision=source["rev"])
            write(receipts, encoded(completed))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-slot", type=int)
    parser.add_argument("--once", action="store_true", help="Extra run, no scheduler state changes")
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--anchor", type=int, help="First UTC day since Unix epoch")
    parser.add_argument("--publish-and-move", action="store_true")
    args = parser.parse_args()
    if args.once and (args.retry_failed or args.first_slot is not None or args.anchor is not None):
        parser.error("--once cannot be combined with a schedule or retry")
    if args.retry_failed and not args.publish_and_move:
        parser.error("Retry requires --publish-and-move")
    if args.publish_and_move and args.anchor is None and not args.retry_failed and not args.once:
        parser.error("Provide --anchor for live runs")
    os.umask(0o077)
    os.chdir(Path(__file__).resolve().parent)
    ROOT.mkdir(parents=True, exist_ok=True)
    state = ROOT/"last-cycle-day"
    with (ROOT/"lock").open("a") as lock:
        # A manual run may still own the lock at the daily slot.
        fcntl.flock(lock, fcntl.LOCK_EX if not args.once else fcntl.LOCK_EX | fcntl.LOCK_NB)
        now = datetime.now(timezone.utc)
        day = int(now.timestamp()) // 86400
        print(now.isoformat(), flush=True)
        if args.publish_and_move and not args.once:
            last = int(state.read_text()) if state.exists() else -1
            if args.retry_failed:
                slot = retry_slot(ROOT, int(now.timestamp()), last)
                day = slot // 86400
            else:
                if not due(day, args.anchor, last):
                    print("Waiting for next 24-hour cycle")
                    return
                slot = day*86400 + (args.first_slot or int(now.timestamp())) % 86400
            progress = ROOT/"cycle-status.txt"
            write(progress, f"{slot} RUNNING {now.isoformat()}")
        try:
            tasks = "456"
            if args.publish_and_move and not args.once and (ROOT/"panel-paused.json").exists():
                paused = read(ROOT/"panel-paused.json")
                require(isinstance(paused, list) and all(t in list("456") for t in paused), "Invalid pause settings")
                tasks = "".join(t for t in tasks if t not in paused)
                if not tasks:
                    write(progress, f"{slot} PAUSED")
                    return
            wiki = Wiki()
            wiki.login()
            print("HRBot rights:", " ".join(f"{r}={r in wiki.rights}"
                  for r in ("edit", "createtalk", "createpage")), flush=True)
            subprocess.run([sys.executable, "-u", "run_all.py"], check=True)
            report = cycle(wiki, args.publish_and_move, tasks)
            if args.once and args.publish_and_move:
                report.update(start=now.isoformat(), end=datetime.now(timezone.utc).isoformat())
                write(ROOT/"once-success.json", encoded(report))
                print("Verified awards:", report["awards"], "Verified discussions:", report["discussions"])
                if report.get("revision"):
                    print("Source diff: https://fa.wikipedia.org/wiki/Special:Diff/"+str(report["revision"]))
                print("ONE-OFF COMPLETE")
            elif args.publish_and_move:
                report.update(slot=slot, start=now.isoformat(), end=datetime.now(timezone.utc).isoformat())
                write(ROOT/"cycle-success.json", encoded(report))
                write(state, str(day))
                write(progress, f"{slot} COMPLETE")
                print("CYCLE COMPLETE", flush=True)
        except Exception as error:
            if args.publish_and_move and not args.once:
                write(progress, f"{slot} FAILED {type(error).__name__}")
            raise


if __name__ == "__main__":
    main()

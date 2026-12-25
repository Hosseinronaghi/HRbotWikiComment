"""One locked UTC cycle for tasks 4, 5 and 6, then verified source cleanup."""
import argparse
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
from wiki_client import Wiki


def due(day, anchor, last):
    return day >= anchor and (day-anchor) % 2 == 0 and day > last


def cycle(wiki, publish):
    sealed = read(OUT/"complete.json")
    plans = {}
    for task in "456":
        plan = live_plan(wiki, OUT, task, [])
        if task == "4":
            for page in plan["changes"]:
                require(not (bodies(page["before"]["text"]) - bodies(page["text"])),
                        "Previous award missing")
        key = save_plan(ROOT, plan)
        print("Task", task, "changes", len(plan["changes"]), "skipped",
              len(plan["skipped"]), ROOT/key/"preview.diff", flush=True)
        plans[task] = key
    candidates = list(select(OUT, awards=True, discussions=True))
    print("Source candidates:", len(candidates), flush=True)
    for row in candidates:
        print(row["category"], row["title"], row["fingerprint"])
    require(snapshot(OUT) == sealed, "Snapshot changed")
    if not publish:
        print("PREVIEW ONLY")
        return
    for task, key in plans.items():
        changed, pending = apply(wiki, ROOT, key, task, 0)
        print("Task", task, "edits", changed, "pending", pending, flush=True)
        require(pending == 0, "Incomplete publication")
    if candidates:
        plan = live_plan(wiki, OUT, "move", [r["fingerprint"] for r in candidates])
        require(snapshot(OUT) == sealed, "Snapshot changed before removal")
        key = save_plan(ROOT, plan)
        print("Source backup and diff:", ROOT/key, flush=True)
        changed, pending = apply(wiki, ROOT, key, "move")
        require(pending == 0, "Incomplete transfer")
        print("Source edits:", changed, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anchor", type=int, help="First UTC day since Unix epoch")
    parser.add_argument("--publish-and-move", action="store_true")
    args = parser.parse_args()
    if args.publish_and_move and args.anchor is None:
        parser.error("Provide --anchor for live runs")
    os.umask(0o077)
    os.chdir(Path(__file__).resolve().parent)
    ROOT.mkdir(parents=True, exist_ok=True)
    state = ROOT/"last-cycle-day"
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        now = datetime.now(timezone.utc)
        day = int(now.timestamp()) // 86400
        print(now.isoformat(), flush=True)
        if args.publish_and_move:
            last = int(state.read_text()) if state.exists() else -1
            if not due(day, args.anchor, last):
                print("Waiting for next 48-hour cycle")
                return
        wiki = Wiki()
        wiki.login()
        subprocess.run([sys.executable, "-u", "run_all.py"], check=True)
        cycle(wiki, args.publish_and_move)
        if args.publish_and_move:
            write(state, str(day))
            print("CYCLE COMPLETE", flush=True)


if __name__ == "__main__":
    main()

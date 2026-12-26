"""One owner, one pending command, fixed actions. No shell or page names from the wiki."""
import argparse
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import traceback
import task8

from archive_requests import OWNER, OWNER_ID
from publication import read, require
from publish import ROOT
from release import encoded, write
from toolforge_cycle import cycle
from wiki_client import Wiki

REQUEST = f"کاربر:{OWNER}/HRBot-requests.json"
STATUS = "کاربر:HRBot/Panel-status"
TTL = 1800
ACTIONS = {"preview": "456", "all": "456", "4": "4", "5": "5", "6": "6"}
SETTINGS = {op+t for op in ("pause", "resume") for t in "456"}


def command(page, now):
    if (page.get("title") != REQUEST or page.get("contentmodel") != "json"
            or any(k in page for k in ("invalid", "redirect", "missing"))):
        return None
    try:
        rev = page["revisions"][0]
        if (rev.get("user") != OWNER or rev.get("userid") != OWNER_ID
                or "userhidden" in rev or "texthidden" in rev):
            return None
        stamp = int(datetime.fromisoformat(rev["timestamp"].replace("Z", "+00:00")).timestamp())
        raw = rev["slots"]["main"]["content"]
        if len(raw) > 1024 or not 0 <= now-stamp < TTL:
            return None
        obj = json.loads(raw)
        if (not isinstance(obj, dict) or set(obj) != {"action", "id", "at"}
                or type(obj["at"]) is not int or abs(obj["at"]-stamp) > 120
                or not re.fullmatch("[a-f0-9]{32}", obj["id"])
                or obj["action"] not in ACTIONS.keys() | SETTINGS):
            return None
        return dict(rev=rev["revid"], **obj)
    except (TypeError, KeyError, ValueError, IndexError):
        return None


def poll(wiki):
    data = wiki.call(titles=REQUEST, prop="info|revisions", rvprop="ids|timestamp|user|userid|content",
                     rvslots="main", curtimestamp=1)
    now = int(datetime.fromisoformat(data["curtimestamp"].replace("Z", "+00:00")).timestamp())
    return command(data["query"]["pages"][0], now)


def optional(name, default=None):
    path = ROOT/name
    return read(path) if path.exists() else default


def summary(report):
    result = {k:report[k] for k in ("start","end","awards","discussions","revision","candidates","matched") if k in report}
    result["tasks"] = {}
    for task, row in report["tasks"].items():
        brief = {k:row[k] for k in ("planned","edits","skipped","pending") if k in row}
        if "edits" in row and row.get("plan"):
            ids = optional(row["plan"]+"/journal.json", {}).values()
            brief["diffs"] = [i for i in ids if type(i) is int][:50]
        result["tasks"][task] = brief
    return result


def view():
    state = optional("panel-state.json", {})
    data = dict(version=1, receipts=optional("archive-receipts.json", {}), paused=optional("panel-paused.json", []),
                manual=state.get("manual"), success=state.get("success"))
    data.update(editorVersion="0.5.0", task8=task8.public(ROOT))
    first = ROOT/"first-slot"
    if first.exists():
        data["first"] = int(first.read_text())
    progress = ROOT/"cycle-status.txt"
    if progress.exists():
        slot, phase, *_ = progress.read_text().split()
        data["scheduled"] = dict(slot=int(slot), phase=phase)
    for name in ("cycle", "once"):
        report = optional(name+"-success.json")
        if report:
            data[name] = summary(report)
    return data


def publish_status():
    # Only update a bot-owned status page on transitions. Never include request text or exception messages.
    data = view()
    if data == optional("panel-sent.json"):
        return
    text = "<nowiki>"+encoded(data)+"</nowiki>"
    require(text.count("<") == 2 and text.count(">") == 2, "Unsafe report")
    wiki = Wiki()
    wiki.login()
    page = wiki.call(titles=STATUS, prop="info|revisions", rvprop="ids|user|userid|content",
                     rvslots="main")["query"]["pages"][0]
    require(page["title"] == STATUS and page["contentmodel"] == "wikitext"
            and "redirect" not in page, "Unexpected report page")
    before = dict(rev=0, text="")
    if "missing" not in page:
        r = page["revisions"][0]
        require(r.get("userid") == 898476 and r.get("user") == "HRBot", "Review status page owner")
        before = dict(rev=r["revid"], text=r["slots"]["main"]["content"])
        require(before["text"].startswith("<nowiki>{"), "Unexpected status page")
    if before["text"] != text:
        wiki.edit(STATUS, before, text, "ربات: وضعیت پنل و وظایف ۴ تا ۶ و ۸")
    write(ROOT/"panel-sent.json", encoded(data))


def announce():
    try:
        publish_status()
    except Exception as exc:
        print("Status unavailable:", type(exc).__name__, str(exc)[:180], flush=True)


def perform(action):
    if action in SETTINGS:
        paused = set(optional("panel-paused.json", []))
        if action.startswith("pause"):
            paused.add(action[-1])
        else:
            paused.discard(action[-1])
        write(ROOT/"panel-paused.json", encoded(sorted(paused)))
        return {}
    tasks = ACTIONS[action]
    wiki = Wiki()
    wiki.login()
    subprocess.run([sys.executable, "-u", "run_all.py"], check=True, timeout=7200)
    report = cycle(wiki, action != "preview", tasks)
    write(ROOT/"panel-result.json", encoded(report))
    return summary(report)


def tick():
    state = optional("panel-state.json", {})
    last = state.get("manual", {})
    if last.get("phase") == "running":
        # tick is serialized by the lifetime lock. A prior worker was interrupted.
        last.update(phase="interrupted", end=int(time.time()))
        write(ROOT/"panel-state.json", encoded(state))
    announce()
    req = poll(Wiki())
    if not req or req["rev"] <= last.get("rev", 0) or req["id"] in state.get("seen", []):
        return
    with (ROOT/"lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if poll(Wiki()) != req:
            return
        job = dict(req, phase="running", start=int(time.time()))
        state.update(manual=job, seen=(state.get("seen", [])+[req["id"]])[-128:])
        write(ROOT/"panel-state.json", encoded(state))
        announce()
        try:
            result = perform(req["action"])
            job.update(phase="done", result=result)
            if req["action"] in ACTIONS and req["action"] != "preview":
                state["success"] = dict(result, end=int(time.time()))
        except Exception as exc:
            traceback.print_exc()
            job.update(phase="failed", error=type(exc).__name__)
        job["end"] = int(time.time())
        write(ROOT/"panel-state.json", encoded(state))
        print("Panel", job["rev"], job["action"], job["phase"], flush=True)
    announce()


def main():
    os.umask(0o077)
    os.chdir(Path(__file__).resolve().parent)
    args = argparse.ArgumentParser()
    args.add_argument("--check", action="store_true")
    options = args.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    if options.check:
        wiki = Wiki()
        wiki.login()
        require("createpage" in wiki.rights, "Status page needs createpage")
        poll(wiki)
        view()
        print("PANEL CHECK OK", flush=True)
        return
    with (ROOT/"panel.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            try:
                tick()
            except Exception:
                traceback.print_exc()
            try:
                task8.tick(ROOT, Wiki())
            except Exception:
                traceback.print_exc()
            announce()
            time.sleep(60)


if __name__ == "__main__":
    main()

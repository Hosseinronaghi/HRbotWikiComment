"""Read-only local status; dates are planned slots, not scheduler guarantees."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import time

ROOT = Path(__file__).resolve().parent/"output"/"publication"
INTERVAL = 24 * 3600


def next_slot(first, now):
    return first if now < first else first + ((now-first)//INTERVAL+1)*INTERVAL


def show_time(slot):
    utc = datetime.fromtimestamp(slot, timezone.utc)
    iran = utc.astimezone(timezone(timedelta(hours=3, minutes=30)))
    return f"{utc:%Y-%m-%d %H:%M} UTC  /  {iran:%Y-%m-%d %H:%M} Tehran"


def status(root=ROOT, now=None):
    now = int(time.time()) if now is None else now
    if not (root/"first-slot").exists():
        print("No local schedule. Check toolforge jobs show hrbot-cycle")
        return
    first = int((root/"first-slot").read_text())
    nxt = next_slot(first, now)
    print("Next scheduled slot:", show_time(nxt))
    print("Interval: 24h between planned slots")
    state = root/"cycle-status.txt"
    if not state.exists() or int(state.read_text().split()[0]) < first:
        print("No run recorded for this schedule")
        return
    slot, phase, *info = state.read_text().split()
    print("Last attempt:", show_time(int(slot)), phase, *info)
    if int(slot) < nxt-INTERVAL:
        print("WARNING: a later scheduled slot has no recorded attempt")
    report = root/"cycle-success.json"
    if not report.exists():
        return
    data = json.loads(report.read_text())
    if data["slot"] < first:
        return
    print("Last successful slot:", show_time(data["slot"]))
    print("Started:", data["start"], "Finished:", data["end"])
    for task, result in data["tasks"].items():
        print("Task", task, "edits", result["edits"], "pending", result["pending"],
              "skipped", result["skipped"], "plan", result["plan"])
    print("Verified awards:", data["awards"], "Verified discussions:", data["discussions"])
    if data.get("revision"):
        print("Source diff: https://fa.wikipedia.org/wiki/Special:Diff/"+str(data["revision"]))
    for item in data["items"]:
        print(item["title"], " | ", item["destination"], " | ", item["url"])


if __name__ == "__main__":
    status()

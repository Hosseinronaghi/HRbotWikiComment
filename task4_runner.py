"""One scheduled task 4 run or a supervised six-hour PAWS loop."""
import argparse
import fcntl
import os
import re
import signal
import subprocess
import sys
import threading
from collections import Counter
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from tempfile import TemporaryDirectory

import gallery
import requests
from bot import collect
from publication import AWARD_PAGE, parts, require
from release import apply, encoded, prepare, save_plan, write
from wiki_client import Wiki

HERE = Path(__file__).resolve().parent
ROOT = HERE/"output"/"publication"
LOG = ROOT/"task4.log"
LINK = re.compile(r"\n<small>\[\[Special:PermanentLink/[0-9]+\|منبع\]\]</small>(?:\n\n|$)")


def bodies(text):
    body = parts(4, text)[1]
    if not body:
        return Counter()
    if body.startswith(gallery.VERSION):
        return gallery.originals(body)
    items = LINK.split(body)
    require(items.pop() == "" and all(s.strip() for s in items), "Unrecognized award layout")
    return Counter(s.strip() for s in items)


def cycle(wiki, root, publish=False):
    rows = collect(4)
    with TemporaryDirectory() as tmp:
        write(Path(tmp)/"awards.json", encoded(rows))
        plan = prepare(wiki, Path(tmp), "4")
    if not plan["changes"]:
        return "بدون تغییر"
    page, = plan["changes"]
    require(page["title"] == AWARD_PAGE, "Invalid destination")
    before = bodies(page["before"]["text"])
    after = bodies(page["text"])
    if before == after and parts(4, page["before"]["text"])[1].startswith(gallery.VERSION):
        return "بدون نشان تازه"
    key = save_plan(root, plan)
    require(not (before-after), "Previous award changed or missing. Review "+key)
    if not publish:
        return "پیش‌نمایش " + key
    wiki.login()
    for title, rev in {(r["source"], r["revision"]) for r in rows}:
        require(wiki.read(title)["rev"] == rev, "Source changed. Refresh "+title)
    count, _ = apply(wiki, root, key, "4", 1)
    return f"ویرایش {count} | نشان {sum(after.values())} | کنارگذاشته {len(plan['skipped'])}"


def log(msg):
    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), msg, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--stdin-password", action="store_true")
    args = parser.parse_args()
    os.chdir(HERE)
    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    if args.stdin_password:
        os.environ["HRBOT_PASSWORD"] = sys.stdin.readline().rstrip("\r\n")
    if args.publish:
        os.environ.setdefault("HRBOT_LOGIN","HRBot@Task04")
        require(os.environ.get("HRBOT_PASSWORD"), "Missing HRBOT_PASSWORD")
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    with (ROOT/"task4.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        log("شروع وظیفهٔ ۴")
        while not stop.is_set():
            wiki = Wiki()
            try:
                with (ROOT/"lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    log(cycle(wiki, ROOT, args.publish))
            except (requests.RequestException, BlockingIOError) as err:
                if not args.loop:
                    raise
                log(type(err).__name__ + " | تلاش دوباره در نوبت بعد")
            finally:
                wiki.session.close()
            if not args.loop or stop.wait(6*3600):
                break
        log("پایان وظیفهٔ ۴")


def start_task4():
    """Prompt in the notebook and pass the password only through a private pipe."""
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT/"task4.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    secret = getpass("HRBot@Task04 BotPassword: ")
    require(secret and "\n" not in secret and "\r" not in secret, "Invalid input")
    with LOG.open("a", encoding="utf-8") as file:
        proc = subprocess.Popen([sys.executable, "-u", str(HERE/"task4_runner.py"),
                                 "--loop", "--publish", "--stdin-password"],
                                cwd=HERE, stdin=subprocess.PIPE, stdout=file, stderr=file,
                                text=True, env=dict(os.environ, HRBOT_LOGIN="HRBot@Task04"))
    proc.stdin.write(secret+"\n")
    proc.stdin.close()
    print("PID",proc.pid, LOG)
    return proc


if __name__ == "__main__":
    main()

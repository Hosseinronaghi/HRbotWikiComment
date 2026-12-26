"""Explicit publication CLI. No wiki writes from check, plan or run_all."""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys

from publication import ENTRY, SOURCE, read, require, digest
from release import prepare, apply, save_plan, encoded, write
from wiki_client import Wiki

OUT = Path("output")
ROOT = OUT/"publication"
INPUTS = ("archive-plan.json", "awards.json", "task6/index.json",
          "task6/report.json", "task6/excluded.json", "task6/failed.json")


def snapshot(out):
    return {name:digest((out/name).read_text(encoding="utf-8")) for name in INPUTS}


class Offline:
    def pages(self, ns, prefix):
        return []

    def read(self, title):
        return dict(rev=0, text="")


def check(out):
    for task in "456":
        p = prepare(Offline(),out,task)
        pages = p["changes"]
        copies = sum(len(ENTRY.findall(x["text"])) for x in pages)
        print("وظیفه",task,"صفحات با فهرست",len(pages),"کنارگذاشته",len(p["skipped"]))
        if task == "5":
            print("گفتگوهای قابل کپی",copies)
        write(out/"offline"/(task+".json"),encoded(p))
    print("بدون ویرایش ویکی، با فرض خالی بودن مقصدها")


def live_plan(wiki, out, task, selected):
    seal = read(out/"complete.json")
    require(snapshot(out) == seal, "Run python -u run_all.py again")
    if task in ("4","5"):
        rows = read(out/("awards.json" if task=="4" else "archive-plan.json"))
        revisions = {(r["source"],r["revision"]) for r in rows}
        for title, rev in revisions:
            require(wiki.read(title)["rev"] == rev, "Source changed, refresh "+title)
    plan = prepare(wiki,out,task,selected)
    require(snapshot(out) == seal, "Inputs changed during planning")
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd",required=True)
    commands.add_parser("check")
    commands.add_parser("login")
    p = commands.add_parser("plan")
    p.add_argument("task",choices=["4","5","6","move"])
    p.add_argument("--section",action="append",default=[])
    p = commands.add_parser("apply")
    p.add_argument("task",choices=["4","5","6","move"])
    p.add_argument("key")
    p.add_argument("--limit",type=int,default=1)
    p = commands.add_parser("auto")
    p.add_argument("task",choices=["4","5","6"])
    for name in ("auto","apply"):
        commands.choices[name].add_argument("--approved",required=True,choices=["4","5","6","move"])
    args = parser.parse_args()
    os.umask(0o077)
    ROOT.mkdir(parents=True,exist_ok=True)
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.cmd == "check":
            return check(OUT)
        wiki = Wiki()
        if args.cmd == "login":
            wiki.login()
            print("HRBot OK")
            return
        if args.cmd in ("auto","apply"):
            require(args.task == args.approved, "Task approval mismatch")
        if args.cmd == "auto":
            subprocess.run([sys.executable,"-u","run_all.py"],check=True)
        if args.cmd in ("plan","auto"):
            selected = getattr(args,"section",[])
            require(bool(selected) == (args.task=="move"), "Use --section only for move")
            plan = live_plan(wiki,OUT,args.task,selected)
            key = save_plan(ROOT,plan)
            print("تغییر",len(plan["changes"]),"کنارگذاشته",len(plan["skipped"]))
            print(ROOT/key/"preview.diff",flush=True)
            print(key,flush=True)
            if args.cmd == "plan" or not plan["changes"]:
                return
        else:
            key = args.key
        wiki.login()
        changed, pending = apply(wiki,ROOT,key,args.task,getattr(args,"limit",0))
        print("ویرایش",changed,"باقی‌مانده",pending)


if __name__ == "__main__":
    main()

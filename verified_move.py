"""Final stage after publication. Preview by default. Never edit an archive."""
import argparse
import fcntl
import os
from activity import inactive, waiting_days

from publication import AWARDS, SOURCE, read, require
from publish import OUT, ROOT, live_plan, snapshot
from release import apply, movable, save_plan

from wiki_client import Wiki


def select(out, awards=False, discussions=False, wiki=None, manual=None):
    messages = {30: [], 60: []}
    for category, row in movable(out):
        if row["source"] != SOURCE or row["review"]:
            continue
        if category == AWARDS:
            if awards:
                yield row
        elif discussions:
            if manual and row["fingerprint"] in manual:
                yield row
            else:
                messages[waiting_days(row["wikitext"])].append(row)
    for days, group in messages.items():
        if group:
            eligible = inactive(wiki or Wiki(), group, days=days)
            yield from (row for row in group if row["fingerprint"] in eligible)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--awards", action="store_true")
    parser.add_argument("--inactive", "--closed", dest="inactive", action="store_true", help="30 days answered, 60 days awaiting reply")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True, parents=True)
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        seal = read(OUT/"complete.json")
        require(snapshot(OUT) == seal, "Refresh collection")
        rows = list(select(OUT, args.awards, args.inactive))
        if not args.awards and not args.inactive:
            require(not args.apply, "Select a scope")
            rows = [r for _, r in movable(OUT) if r["source"] == SOURCE]
        for row in rows:
            print(row["fingerprint"], row["category"], row["title"])
        if not rows or not (args.awards or args.inactive):
            print("No source edit")
            return
        wiki = Wiki()
        plan = live_plan(wiki, OUT, "move", [r["fingerprint"] for r in rows])
        require(snapshot(OUT) == seal, "Collection changed")
        key = save_plan(ROOT, plan)
        print(ROOT/key/"preview.diff", flush=True)
        if args.apply:
            wiki.login()
            print("Source edits, pending:", apply(wiki, ROOT, key, "move"))


if __name__ == "__main__":
    main()

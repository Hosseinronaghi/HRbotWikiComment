"""Final stage after publication. Preview by default. Never edit an archive."""
import argparse
import fcntl
import os
import mwparserfromhell as mw

from publication import AWARDS, SOURCE, read, require
from publish import OUT, ROOT, live_plan, snapshot
from release import apply, movable, save_plan
from threads import signatures
from wiki_client import Wiki


def closed(text):
    """A matching outer pair must enclose the whole discussion, including replies."""
    code = mw.parse(text)
    nodes = [n for n in code.nodes if str(n).strip()]
    if len(nodes) < 4 or not isinstance(nodes[0], mw.nodes.Heading):
        return False
    pairs = {"بسته": "پایان بسته", "بسته شد": "پایان بسته",
             "archive top": "archive bottom", "discussion top": "discussion bottom"}
    def name(n):
        return str(n.name).strip().lower().replace("_", " ") if isinstance(n, mw.nodes.Template) else ""
    markers = [n for n in nodes if name(n) in set(pairs) | set(pairs.values())]
    return (len(markers) == 2 and name(nodes[1]) in pairs
            and pairs[name(nodes[1])] == name(nodes[-1]))


def select(out, awards=False, discussions=False):
    for category, row in movable(out):
        if row["source"] != SOURCE or row["review"]:
            continue
        text = row["wikitext"]
        if category == AWARDS:
            if not awards:
                continue
            # A thread with replies must be closed or explicitly selected.
            if not closed(text) and (len(list(signatures(text))) > 1 or
                                     len(mw.parse(text).filter_headings()) > 1):
                continue
        elif not discussions or not closed(text):
            continue
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--awards", action="store_true")
    parser.add_argument("--closed", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True, parents=True)
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        seal = read(OUT/"complete.json")
        require(snapshot(OUT) == seal, "Refresh collection")
        rows = list(select(OUT, args.awards, args.closed))
        if not args.awards and not args.closed:
            require(not args.apply, "Select a scope")
            rows = [r for _, r in movable(OUT) if r["source"] == SOURCE]
        for row in rows:
            print(row["fingerprint"], row["category"], row["title"])
        if not rows or not (args.awards or args.closed):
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

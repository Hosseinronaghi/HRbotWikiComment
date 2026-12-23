"""Build publication plans without editing any page."""
import hashlib
import json
import re
from pathlib import Path
from archive_plan import SOURCE, KEEP
from detection import CATEGORIES, AWARDS
from storage import fingerprint
from task6 import ROOT, safe_label
from review import SNAPSHOT_TOPICS

AWARD_PAGE = "کاربر:Hosseinronaghi/نشان‌های دوستان"
PROHIBIT = re.compile(r"\{\{\s*(?:nobots|bots|ربات‌ها|بدون ربات|ربات ممنوع)\s*(?:\||})", re.I)
UNSAFE = re.compile(r"~{3}|\{\{\s*(?:safe)?(?:subst|جا|جایگزین|نسخ)\s*:|<!--\s*HRBot", re.I)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sources(rows):
    seen = set()
    for row in rows:
        key = row["fingerprint"]
        require(key == fingerprint(row["wikitext"]) and key not in seen, "Invalid or duplicate section")
        seen.add(key)
        require(row["source"] == SOURCE or re.fullmatch(re.escape(SOURCE)+r"/(?:بایگانی|آرشیو|archive)[ /]*\d+", row["source"], re.I), "Source outside scope")
        require(type(row["revision"]) is int and row["revision"] > 0, "Bad revision")
        yield row


def wrap(task, body):
    return f"<!-- HRBot Task0{task} START -->\n{body}\n<!-- HRBot Task0{task} END -->"


def parts(task, previous):
    start, end = wrap(task, "").split("\n\n")
    require(not PROHIBIT.search(previous), "Bot exclusion")
    if not previous:
        return "", "", ""
    require(previous.count(start) == previous.count(end) == 1, "Missing or repeated HRBot markers")
    prefix, rest = previous.split(start)
    require(end in rest, "Reversed markers")
    body, suffix = rest.split(end)
    return prefix, body.strip("\n"), suffix


def change(wiki, task, title, body, before=None):
    before = before or wiki.read(title)
    left, old, right = parts(task, before["text"])
    text = left + wrap(task, body) + right
    require(len(text.encode()) <= 100000, title + " exceeds capacity")
    return dict(title=title, before=before, text=text)


def awards(wiki, out, skipped):
    blocks = []
    for row in sources(read(out/"awards.json")):
        require(row["category"] == AWARDS, "Invalid award")
        body = row["wikitext"]
        if row["review"] or UNSAFE.search(body) or KEEP.search(body):
            skipped.append(row["fingerprint"])
            continue
        blocks.append(body + "\n<small>[[Special:PermanentLink/"+str(row["revision"])+"|منبع]]</small>")
    require(blocks, "No eligible awards")
    return [change(wiki, 4, AWARD_PAGE, "\n\n".join(blocks))]

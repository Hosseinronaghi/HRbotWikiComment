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


BOARDS = set("کاربران|مقاله‌ها|فنی|مدیریتی|نظرخواهی‌ها|اجرایی|گوناگون|سیاست‌ها و رهنمودها|قهوه‌خانه|ویکی‌پروژه‌ها|انتخابات و دسترسی‌ها".split("|"))


def index(wiki, out, skipped):
    folder = out/"task6"
    report = read(folder/"report.json")
    rows = read(folder/"index.json")
    excluded = read(folder/"excluded.json")
    require(rows and len(rows) == report["groups"] and len(excluded) == report["excluded"], "Incomplete index")
    require(not read(folder/"failed.json") and not any(report["methods"].get(k) for k in ("budget", "unavailable")), "Pending comparisons")
    ids = [r["revid"] for r in excluded]
    groups = {}
    for r in rows:
        cat = r["category"]
        require(cat in BOARDS and r["revisions"], "Invalid group")
        ids.extend(r["revisions"])
        label = safe_label(r["title"]+" — "+(r["section"] or "بخش نامشخص"))
        topic = safe_label(r["topic"])
        diffs = "، ".join(f"[[Special:Diff/{i}|{i}]]" for i in r["revisions"])
        flag = " (نیازمند بازبینی)" if r["review"] or r["topic_review"] else ""
        dates = [r[k][:10] for k in ("first","last")]
        require(all(re.fullmatch(r"\d{4}-\d\d-\d\d", s) for s in dates), "Invalid date")
        line = f"* [[Special:PermanentLink/{r['revisions'][0]}|{label}]] — {topic}{flag} — {dates[0]} تا {dates[1]} — {diffs}"
        groups.setdefault(cat, []).append(line)
    require(all(type(i) is int and i > 0 for i in ids) and len(set(ids)) == len(ids) == report["total"], "Revision imbalance")
    result = []
    home = ["== نمایهٔ مشارکت در گفتگوها ==", "عنوان‌ها و موضوعات به‌صورت خودکار استخراج شده‌اند."]
    for cat, lines in sorted(groups.items()):
        home.append(f"=== {cat} ===")
        for n, block in enumerate(paginate(lines, 100, f"== {cat} ==\n", 6), 1):
            dest = f"{ROOT}/{cat}/{n}"
            result.append(change(wiki, 6, dest, block))
            home.append(f"* [[{dest}|صفحهٔ {n}]]")
    active = {p["title"] for p in result}
    for title in wiki.pages(2, ROOT.split(":",1)[1]+"/"):
        if title not in active and numbered(title, ROOT, BOARDS):
            before = wiki.read(title)
            if "<!-- HRBot Task06 START -->" in before["text"]:
                result.append(change(wiki, 6, title, f"[[{ROOT}|نمایهٔ به‌روز]]", before))
    return result + [change(wiki, 6, ROOT, "\n".join(home))]


def numbered(title, root, categories):
    base, sep, n = title.rpartition("/")
    return sep and re.fullmatch("[1-9][0-9]*", n) and base in {root+"/"+cat for cat in categories}


def paginate(lines, count, header, task):
    batch = []
    for line in lines:
        if batch and (len(batch) >= count or len(wrap(task, header+"\n".join(batch+[line])).encode()) > 100000):
            yield header+"\n".join(batch)
            batch = []
        batch.append(line)
    if batch:
        yield header+"\n".join(batch)

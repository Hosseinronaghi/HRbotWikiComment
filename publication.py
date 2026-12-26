"""Build publication plans without editing any page."""
import gallery
import discussion_layouts as layout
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


def unsafe(body):
    if re.search(r"<!--\s*/?HRBot", body, re.I):
        return True
    active = re.sub(r"<nowiki\s*>.*?</nowiki\s*>", "", body, flags=re.I | re.S)
    return bool(UNSAFE.search(active))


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
    before = wiki.read(AWARD_PAGE)
    old = parts(4, before["text"])[1]
    blocks = gallery.stored(old)
    for row in sources(read(out/"awards.json")):
        require(row["category"] == AWARDS, "Invalid award")
        body = row["wikitext"]
        if row["review"] or unsafe(body) or KEEP.search(body):
            skipped.append(row["fingerprint"])
            continue
        blocks.setdefault(row["fingerprint"], row)
    require(blocks, "No eligible awards")
    return [change(wiki, 4, AWARD_PAGE, gallery.render(list(blocks.values())), before)]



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
        diffs = "، ".join(f"[[Special:Diff/{i}|{layout.fa(i)}]]" for i in r["revisions"])
        flag = ' <small style="background:#fff1cb;color:#674500;padding:2px 5px">نیازمند بازبینی</small>'  if r["review"] or r["topic_review"] else ""
        dates = [r[k][:10] for k in ("first","last")]
        require(all(re.fullmatch(r"\d{4}-\d\d-\d\d", s) for s in dates), "Invalid date")
        period = " تا ".join(layout.fa(d) for d in dict.fromkeys(dates))
        line = (f"|-\n| [[Special:PermanentLink/{r['revisions'][0]}|{label}]]<br><small>{topic}</small>{flag}"
                f'\n| <bdi>{period}</bdi>\n| {diffs}')
        groups.setdefault(cat, []).append(line)
    require(all(type(i) is int and i > 0 for i in ids) and len(set(ids)) == len(ids) == report["total"], "Revision imbalance")
    result = []
    totals = {}
    for cat, lines in sorted(groups.items()):
        blocks = list(paginate(lines, 100, "", 6))
        nums = list(range(1,len(blocks)+1))
        totals[cat] = {}
        for n, block in enumerate(blocks, 1):
            totals[cat][n] = block.count("|-\n")
            dest = f"{ROOT}/{cat}/{n}"
            result.append(change(wiki, 6, dest, layout.index_page(ROOT,cat,n,nums,block)))
    home = layout.overview(layout.INDEX,totals,ROOT,len(ids)-len(excluded))
    active = {p["title"] for p in result}
    for title in wiki.pages(2, ROOT.split(":",1)[1]+"/"):
        if title not in active and numbered(title, ROOT, BOARDS):
            before = wiki.read(title)
            if "<!-- HRBot Task06 START -->" in before["text"]:
                result.append(change(wiki, 6, title, f"[[{ROOT}|نمایهٔ به‌روز]]", before))
    return result + [change(wiki, 6, ROOT, home)]


def numbered(title, root, categories):
    base, sep, n = title.rpartition("/")
    return sep and re.fullmatch("[1-9][0-9]*", n) and base in {root+"/"+cat for cat in categories}


def paginate(lines, count, header, task):
    batch = []
    for line in lines:
        if batch and (len(batch) >= count or len(wrap(task, header+"\n".join(batch+[line])).encode()) > 98000):
            yield header+"\n".join(batch)
            batch = []
        batch.append(line)
    if batch:
        yield header+"\n".join(batch)


TOPICS = set(CATEGORIES) - {AWARDS}
ARCHIVE_HOME = SOURCE + "/نمایهٔ موضوعی"
ENTRY = re.compile(r"<!-- HRBot item ([a-f0-9]{64}) -->\n(.*?)\n<!-- /HRBot item -->", re.S)


def entry(row):
    body = row["wikitext"].strip()
    return (f"<!-- HRBot item {row['fingerprint']} -->\n{body}\n<!-- /HRBot item -->"
            f"\n<small>[[Special:PermanentLink/{row['revision']}|منبع]]</small>")


def eligible(out, skipped):
    for row in sources(read(out/"archive-plan.json")):
        if row["status"] != "candidate":
            continue
        key = row["fingerprint"]
        cat = SNAPSHOT_TOPICS.get(key) if row["review"] else row["category"]
        if not cat or not row["title"] or KEEP.search(row["wikitext"]) or unsafe(row["wikitext"]):
            skipped.append(key)
            continue
        require(cat in TOPICS, "Unknown topic")
        yield cat, row


def archive(wiki, out, skipped, selected=None):
    pages, known = inventory(wiki)
    for cat, row in eligible(out, skipped):
        key = row["fingerprint"]
        if key in known:
            if not known[key]:
                skipped.append(key)
            continue
        if selected is not None and row["source"] == SOURCE and key not in selected:
            continue
        bucket = pages.setdefault(cat, {})
        n = max(bucket, default=1)
        block = entry(row)
        while True:
            title = f"{SOURCE}/{cat}/{n}"
            if n not in bucket:
                before = wiki.read(title)
                require(not before["rev"], "New destination appeared, replan")
                bucket[n] = [before, "", 0]
            before, body, count = bucket[n]
            left, _, right = parts(5, before["text"])
            new = body+"\n\n"+block if body else block
            if count < 30 and len((left+wrap(5,new)+right).encode()) <= 98000:
                bucket[n] = [before, new, count+1]
                break
            if not body:
                raise ValueError("Oversized section "+key)
            n += 1
    result = []
    totals = {}
    for cat, bucket in sorted(pages.items()):
        totals[cat] = {}
        for n, (before, body, count) in sorted(bucket.items()):
            dest = f"{SOURCE}/{cat}/{n}"
            decorated = layout.archive_page(ARCHIVE_HOME,SOURCE,cat,n,sorted(bucket),body,count)
            result.append(change(wiki, 5, dest, decorated, before))
            totals[cat][n] = count
    home = layout.overview(layout.ARCHIVE,totals,SOURCE)
    require(result, "No archives")
    return result + [change(wiki, 5, ARCHIVE_HOME, home)]


def inventory(wiki):
    pages, known = {}, {}
    for title in wiki.pages(3, SOURCE.split(":",1)[1]+"/"):
        if not numbered(title, SOURCE, TOPICS):
            continue
        _, cat, n = title.rsplit("/", 2)
        before = wiki.read(title)
        _, body, _ = parts(5, before["text"])
        body = layout.records(body)
        items = ENTRY.findall(body)
        require(0 < len(items) <= 30 and len(items) == body.count("<!-- HRBot item ") == body.count("<!-- /HRBot item -->"), "Malformed archive "+title)
        for key, text in items:
            actual = fingerprint(text)
            require(key not in known and actual not in known, "Duplicate archive item "+key+" in "+title)
            if actual != key:
                # A later wiki edit is not evidence that the source has a complete copy.
                # Reserve both identities to prevent a re-copy. Neither can authorize removal.
                known[key] = known[actual] = ""
                print("Preserving edited archive item", title, key, flush=True)
            else:
                known[key] = title
        pages.setdefault(cat, {})[int(n)] = [before, body, len(items)]
    return pages, known

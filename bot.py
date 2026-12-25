"""Read-only Persian Wikipedia discussion collector."""
import argparse
from storage import snapshot, fingerprint
import json
import re
from pathlib import Path
import requests
import mwparserfromhell
from detection import AWARDS, evidence, structured_gift
from review import classify_rows
from threads import metadata, signatures

API = "https://fa.wikipedia.org/w/api.php"
SOURCE = "بحث کاربر:Hosseinronaghi"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "HRbotWikiComment/1.0.0 (https://fa.wikipedia.org/wiki/User:HRBot)"

def normalize(s):
    return re.sub(r"\s+", " ", s.replace("ي","ی").replace("ك","ک").replace("\u200c"," ")).strip()

def classify(title, body):
    category, review, _ = evidence(title, body)
    return category, review

def sections(text):
    code = mwparserfromhell.parse(text)
    lead = str(code.get_sections(levels=[2], include_lead=True)[0])
    if not lead.lstrip().startswith("==") and next(signatures(lead), None):
        yield "", lead
    for section in code.get_sections(levels=[2], include_lead=False, include_headings=True):
        headings = section.filter_headings(recursive=False)
        if headings:
            yield str(headings[0].title).strip(), str(section)

def query(**params):
    response = SESSION.get(API, params={"action":"query","format":"json","formatversion":2,"maxlag":5,**params}, timeout=45)
    response.raise_for_status()
    data = response.json()
    if "error" in data:
        raise RuntimeError(data["error"])
    return data

def archives(owner="Hosseinronaghi"):
    continuation = {}
    while True:
        data = query(list="allpages", apnamespace=3, apprefix=owner+"/", aplimit=100, apfilterredir="nonredirects", **continuation)
        for page in data["query"]["allpages"]:
            if re.search(r"بایگانی|آرشیو|archive", page["title"], re.I):
                yield page["title"]
        continuation = data.get("continue")
        if not continuation:
            break

def read_page(title):
    data = query(titles=title, prop="revisions", rvprop="ids|content", rvslots="main")
    page = data["query"]["pages"][0]
    rev = page["revisions"][0]
    return rev["revid"], rev["slots"]["main"]["content"]

def analyze_page(page):
    revision, text = read_page(page)
    rows = []
    for title, body in sections(text):
        rows.append(dict(title=title, source=page, revision=revision, wikitext=body))
    return revision, rows


def collect(task, include_legacy=True):
    pages = [SOURCE]
    if task == 4 or include_legacy:
        pages.extend(sorted(set(archives())))
    seen = {}
    for offset in range(0, len(pages), 50):
        batch = pages[offset:offset+50]
        info = query(titles="|".join(batch), prop="info")["query"]["pages"]
        revisions = {p["title"]: p["lastrevid"] for p in info if "lastrevid" in p}
        for page in batch:
            for row in snapshot(page, revisions.get(page), analyze_page):
                key = fingerprint(row["wikitext"])
                origin = dict(source=page, revision=row["revision"])
                if key in seen:
                    seen[key]["origins"].append(origin)
                else:
                    seen[key] = dict(row, origins=[origin], fingerprint=key)
    rows = classify_rows(list(seen.values()), query)
    for row in rows:
        row["thread"] = metadata(row["wikitext"], row["source"])
        if (row["source"] == SOURCE and row["category"] == "پیام‌های دوستانه"
                and not row["review"] and structured_gift(row["title"], row["wikitext"])):
            row.update(category=AWARDS, subtopic="هدیه")
        if not row["title"]:
            row["review"] = True
            row["evidence"]["reasons"].append("پیام بدون عنوان")
    return [r for r in rows if task != 4 or r["category"] == AWARDS]

def main():
    parser = argparse.ArgumentParser(description="Read-only preview")
    parser.add_argument("task", type=int, choices=[4,5])
    parser.add_argument("--current-only", action="store_true", help="Task 5: skip legacy archives")
    args = parser.parse_args()
    rows = collect(args.task, include_legacy=not args.current_only)
    out = Path("output")
    out.mkdir(exist_ok=True)
    (out / f"task{args.task}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Preview: {len(rows)} sections. No wiki edits.")

if __name__ == "__main__":
    main()

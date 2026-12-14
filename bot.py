"""Read-only Persian Wikipedia discussion collector."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import requests
import mwparserfromhell

API = "https://fa.wikipedia.org/w/api.php"
SOURCE = "بحث کاربر:Hosseinronaghi"
RULES = {
    "نشان‌ها و تقدیرها": r"barnstar|این نشان|این ستاره|نشان افتخار|نشان از خودگذشتگی|تقدیم به شما|ستاره افتخار",
    "مشکلات فنی": r"پودمان|اسکریپت|خطای|خطا|مشکل فنی|جاوااسکریپت|ابزار|ربات|الگو|باگ",
    "موارد اجرایی": r"مدیریت|قطع دسترسی|حذف سریع|درخواست|نظرخواهی|سیاست|رهنمود|انتقال|واگردانی",
    "پرسش و پاسخ": r"پرسش|سؤال|سوال|چگونه|چطور|راهنمایی|[؟?]",
}
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "HRbotWikiComment/0.4 (https://fa.wikipedia.org/wiki/User:HRBot)"

def normalize(s):
    return re.sub(r"\s+", " ", s.replace("ي","ی").replace("ك","ک").replace("\u200c"," ")).strip()

def classify(title, body):
    scores = {}
    for category, pattern in RULES.items():
        title_text = normalize(title)
        body_text = normalize(body)
        if category == "پرسش و پاسخ":
            pattern = pattern.replace("|[؟?]", "")
        scores[category] = 5 * min(2, len(re.findall(pattern, title_text, re.I))) + min(2, len(re.findall(pattern, body_text, re.I)))
        if category == "پرسش و پاسخ" and re.search(r"[؟?]", title_text):
            scores[category] += 2
    ranked = sorted(scores, key=scores.get, reverse=True)
    top = ranked[0]
    if scores[top] == 0:
        return "گوناگون", True
    return top, scores[top] < 4 or scores[top] == scores[ranked[1]]

def sections(text):
    code = mwparserfromhell.parse(text)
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

def archives():
    continuation = {}
    while True:
        data = query(list="allpages", apnamespace=3, apprefix="Hosseinronaghi/", aplimit=100, apfilterredir="nonredirects", **continuation)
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

def collect(task, include_legacy=True):
    pages = [SOURCE]
    if task == 4 or include_legacy:
        pages.extend(sorted(set(archives())))
    seen = {}
    rows = []
    for page in pages:
        revision, text = read_page(page)
        for title, body in sections(text):
            category, review = classify(title, body)
            if task == 4 and category != "نشان‌ها و تقدیرها":
                continue
            key = hashlib.sha256(body.strip().encode()).hexdigest()
            origin = dict(source=page, revision=revision)
            if key in seen:
                seen[key]["origins"].append(origin)
                continue
            row = dict(title=title, category=category, review=review, source=page, revision=revision, wikitext=body, origins=[origin])
            seen[key] = row
            rows.append(row)
    return rows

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

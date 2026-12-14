"""Task 6: read-only index of public discussion contributions."""
import argparse
import json
import re
from collections import defaultdict, Counter
from pathlib import Path
from bot import query, normalize
from revision_sections import resolve

USER = "Hosseinronaghi"
ROOT = "کاربر:Hosseinronaghi/گفتگوها"
# Odd namespaces are talk namespaces; project namespace 4 hosts noticeboards.
NAMESPACES = "1|3|4|5|7|9|11|13|15|101|119|829"
RULES = [
    ("انتخابات و دسترسی‌ها", r"درخواست (?:مدیریت|دیوان سالاری|دسترسی)|انتخابات|نظرخواهی مدیریت"),
    ("مدیریتی", r"تابلوی اعلانات مدیران|تابلو اعلانات مدیران|تام(?:/|$)|قطع دسترسی|هیئت نظارت|درخواست بازبینی قطع دسترسی"),
    ("فنی", r"قهوه خانه/فنی|درخواست ربات|سیاست ربات رانی/درخواست مجوز|تابلوی اعلانات فنی|پودمان|ویرایشگر نیمه خودکار|اشتباه یاب"),
    ("نظرخواهی‌ها", r"نظرخواهی|درخواست انتقال|درخواست ادغام"),
    ("سیاست‌ها و رهنمودها", r"سیاست|رهنمود|شیوه نامه|قواعد نام"),
    ("ویکی‌پروژه‌ها", r"ویکی پروژه"),
    ("اجرایی", r"درخواست|تابلوی اعلانات|هماهنگی"),
    ("قهوه‌خانه", r"قهوه خانه"),
]

def classify_page(title, ns, section=""):
    if ns == 3:
        return "کاربران"
    if ns == 1:
        return "مقاله‌ها"
    if ns in (11, 829):
        return "فنی"
    s = normalize(title)
    for category, pattern in RULES:
        if re.search(pattern, s, re.I):
            return category
    if ns in (4,5):
        for category, pattern in RULES:
            if re.search(pattern, normalize(section), re.I):
                return category
    return "گوناگون"

def section_hint(comment):
    match = re.match(r"\s*/\*\s*(.*?)\s*\*/", comment or "")
    return match.group(1).strip() if match else ""

def contributions(limit=0):
    continuation = {}
    count = 0
    while True:
        data = query(list="usercontribs", ucuser=USER, ucnamespace=NAMESPACES,
                     ucprop="ids|title|timestamp|comment|flags", uclimit=100,
                     **continuation)
        for edit in data["query"]["usercontribs"]:
            yield edit
            count += 1
            if limit and count >= limit:
                return
        continuation = data.get("continue")
        if not continuation:
            return

def build_index(edits):
    groups = {}
    seen = set()
    for edit in edits:
        rev = edit["revid"]
        if rev in seen:
            continue
        seen.add(rev)
        title = edit["title"]
        section = section_hint(edit.get("comment", "")) or edit.get("resolved_section", "")
        category = classify_page(title, edit["ns"], section)
        # Without a section hint, avoid merging unrelated edits on the same page.
        key = (edit.get("pageid", title), section if section else rev)
        if key not in groups:
            groups[key] = dict(title=title, section=section, category=category,
                               first=edit["timestamp"], last=edit["timestamp"],
                               revisions=[], titles=[], resolution=edit.get("resolution", "summary" if section else "unknown"))
        row = groups[key]
        row["first"] = min(row["first"], edit["timestamp"])
        row["last"] = max(row["last"], edit["timestamp"])
        row["revisions"].append(rev)
        if title not in row["titles"]:
            row["titles"].append(title)
    return sorted(groups.values(), key=lambda row: row["last"], reverse=True)

def safe_label(value):
    # Prevent raw edit-summary markup from being interpreted as wikitext.
    return str(value).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace("[","&#91;").replace("]","&#93;").replace("{","&#123;").replace("}","&#125;").replace("|","&#124;").replace("\n"," ").replace("~","&#126;").replace("'","&#39;")

def export(rows, out, page_limit=100):
    out.mkdir(parents=True, exist_ok=True)
    (out/"index.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
    categories = defaultdict(list)
    for row in rows:
        categories[row["category"]].append(row)
    index = ["== نمایهٔ مشارکت در گفتگوها ==", "نمایهٔ آزمایشی؛ عنوان بخش از خلاصهٔ ویرایش یا مقایسهٔ نسخه‌ها استخراج شده و ممکن است نیازمند بررسی باشد."]
    for category, items in sorted(categories.items()):
        index.append(f"=== {category} ===")
        for offset in range(0,len(items),page_limit):
            page = offset//page_limit+1
            destination = f"{ROOT}/{category}/{page}"
            index.append(f"* [[{destination}|صفحهٔ {page}]]")
            lines = [f"== {category} =="]
            for row in items[offset:offset+page_limit]:
                label = safe_label(row["title"] + (" — "+row["section"] if row["section"] else " — بخش نامشخص"))
                rev = row["revisions"][0]
                diffs = "، ".join(f"[[Special:Diff/{r}|{r}]]" for r in row["revisions"])
                lines.append(f"* [[Special:PermanentLink/{rev}|{label}]] — {row['first'][:10]} تا {row['last'][:10]} — {len(row['revisions'])} ویرایش — {diffs}")
            (out/f"{category}-{page}.wiki").write_text("\n".join(lines)+"\n",encoding="utf-8")
    (out/"index.wiki").write_text("\n".join(index)+"\n",encoding="utf-8")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=200,help="Maximum edits; 0 means all public matching contributions")
    parser.add_argument("--resolve-budget",type=int,default=200,help="Maximum new revision pairs; cached results reused")
    args = parser.parse_args()
    if args.limit < 0 or args.resolve_budget < 0:
        parser.error("limit must be nonnegative")
    rows = build_index(resolve(contributions(args.limit), Path("output/task6-cache.sqlite"), args.resolve_budget))
    export(rows, Path("output/task6"))
    print(f"ویرایش‌ها: {sum(len(r['revisions']) for r in rows)}")
    print(f"گروه‌های پیشنهادی: {len(rows)}")
    print(f"گروه‌های بدون عنوان بخش: {sum(not r['section'] for r in rows)}")
    for category,count in Counter(r["category"] for r in rows).most_common():
        print(f"- {category}: {count}")
    print("No wiki edits.")

if __name__ == "__main__":
    main()

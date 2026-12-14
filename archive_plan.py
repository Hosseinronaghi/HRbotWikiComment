"""Safe archive planning, version 0.9.0. No wiki writes."""
from datetime import datetime, timezone
import argparse
from collections import Counter
import re
import json
from pathlib import Path
from bot import collect, SOURCE
from review import review_sheet
from audit import archive_audit, compare_topics, save
from threads import movements

from detection import dates, AWARDS, discussion
KEEP = re.compile(r"عدم بایگانی|بایگانی نشود|بایگانی نکن|do not archive|noarchive|nobots|bots\s*\|", re.I)


def plan(rows, now=None, page_limit=30, byte_limit=100000):
    if page_limit < 1 or byte_limit < 1:
        raise ValueError("Invalid page limits")
    result = []
    sizes = {}
    rows = list(rows)
    stamps_by_id = {id(r): dates(discussion(r["wikitext"]).strip_code(keep_template_params=True)) for r in rows}
    def order(row):
        stamps = stamps_by_id[id(row)]
        return (not bool(stamps), stamps[0] if stamps else datetime.max.replace(tzinfo=timezone.utc))
    for row in sorted(rows, key=order):
        item = dict(row)
        stamps = stamps_by_id[id(row)]
        item["first_activity"] = stamps[0].isoformat() if stamps else None
        item["last_activity"] = stamps[-1].isoformat() if stamps else None
        reasons = []
        if row.get("title") == "":
            reasons.append("پیام بدون عنوان در مقدمه")
        if KEEP.search(row["wikitext"]):
            reasons.append("احتمال منع بایگانی")
        category = row["category"]
        if category == "نشان‌ها و تقدیرها":
            reasons.append("وظیفهٔ ۴ مستقل است")
        elif row["review"]:
            category = "گوناگون"
        item["suggested_category"] = row["category"]
        item["category"] = category
        item["destination"] = None
        size = len((row["wikitext"]+"\n\n").encode("utf-8"))
        if size > byte_limit:
            reasons.append("بحث بزرگ؛ نیازمند بررسی")
        if not reasons:
            page, count, used = sizes.get(category, (1, 0, 0))
            if count >= page_limit or used + size > byte_limit:
                page, count, used = page+1, 0, 0
            item["destination"] = f"{SOURCE}/{category}/{page}"
            sizes[category] = (page, count+1, used+size)
        item["reasons"] = reasons
        item["status"] = "keep" if reasons else "candidate"
        result.append(item)
    return result

def run():
    parser = argparse.ArgumentParser(description="Read-only topic organization")
    parser.add_argument("--current-only", action="store_true")
    args = parser.parse_args()
    out = Path("output")
    out.mkdir(exist_ok=True)
    all_rows = collect(5)
    tracking = out/"locations.json"
    previous = json.loads(tracking.read_text(encoding="utf-8")) if tracking.exists() else {}
    locations, changes = movements(all_rows, previous)
    save(out, "locations.json", locations)
    history_file = out/"movements.json"
    past = json.loads(history_file.read_text(encoding="utf-8")) if history_file.exists() else []
    save(out, "movements.json", past + [c for c in changes if c not in past])
    awards = [r for r in all_rows if r["category"] == AWARDS]
    rows = plan([r for r in all_rows if not args.current_only or r["source"] == SOURCE])
    review_sheet(rows, out)
    matches = archive_audit(all_rows, out)
    if not args.current_only:
        compare_topics(rows, out)
    for name, items in [("awards", awards), ("awards-review", [r for r in awards if r["review"]]),
                        ("topics-review", [r for r in rows if r["review"] and r["category"] != AWARDS])]:
        (out/(name+".json")).write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    (out/"archive-plan.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"awards-preview.wiki").write_text("\n\n".join(x["wikitext"]+"\n<small>[[Special:PermanentLink/"+str(x["revision"])+"|منبع]]</small>" for x in awards if not x["review"]),encoding="utf-8")
    grouped = {}
    for item in rows:
        if item["status"] == "candidate":
            grouped.setdefault(item["destination"], []).append(item["wikitext"])
    (out/"archive-preview.wiki").write_text("\n\n".join("<!-- مقصد پیشنهادی: "+dest+" -->\n"+"\n\n".join(parts) for dest,parts in grouped.items()),encoding="utf-8")
    report = ["# گزارش آزمایشی", "", f"نشان‌ها: {len(awards)}", f"گفتگوها: {len(rows)}", ""]
    report.append(f"تطبیق متن امضاشده در چند عنوان یا صفحه: {matches}")
    for category,count in Counter(x["category"] for x in rows).items():
        report.append(f"- {category}: {count}")
    report.append(f"موضوع نیازمند بازبینی: {sum(bool(x['review']) for x in rows)}")
    report += ["", "منابع بررسی‌شده دارای گفتگو:"]
    origins = Counter(o["source"] for x in rows for o in x.get("origins", []))
    for source,count in sorted(origins.items()):
        report.append(f"- {source}: {count}")
    report.append(f"نسخه‌های تکراری دقیق: {sum(max(0,len(x.get('origins',[]))-1) for x in rows)}")
    report += ["", "صفحات پیشنهادی:"]
    for dest,parts in grouped.items():
        report.append(f"- {dest}: {len(parts)}")
    index = ["== فهرست موضوعی گفتگوها =="]
    for dest in grouped:
        index.append(f"* [[{dest}]] ({len(grouped[dest])})")
    (out/"index-preview.wiki").write_text("\n".join(index)+"\n",encoding="utf-8")
    report += ["", "دلایل عدم بایگانی (ممکن است هم‌پوشانی داشته باشند):"]
    for reason,count in Counter(r for x in rows for r in x["reasons"]).most_common():
        report.append(f"- {reason}: {count}")
    report.append(f"بحث دارای تاریخ قابل تشخیص: {sum(bool(x['last_activity']) for x in rows)}")
    report += ["",f"نامزد بایگانی: {sum(x['status']=='candidate' for x in rows)}","", "هیچ ویرایشی انجام نشده است."]
    (out/"report.md").write_text("\n".join(report),encoding="utf-8")
    from dashboard import render
    render(out, rows)
    print("\n".join(report))

if __name__ == "__main__":
    run()

"""Safe archive planning, version 0.4.0. No wiki writes."""
from datetime import datetime, timezone
import argparse
from collections import Counter
import re
import json
from pathlib import Path
from bot import collect, SOURCE

MONTHS = dict(zip("ژانویه فوریه مارس آوریل مه ژوئن ژوئیه اوت سپتامبر اکتبر نوامبر دسامبر".split(), range(1,13)))
MONTHS.update({"ژانویهٔ":1,"فوریهٔ":2,"ژوئن":6,"ژوئیهٔ":7,"جولای":7,"آگوست":8,"می":5,"آپریل":4})
MONTHS.update(dict(zip("January February March April May June July August September October November December".split(), range(1,13))))
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩","01234567890123456789")
DATE = re.compile(r"(\d{1,2}):(\d{2})[،,]?\s+(\d{1,2})\s+([\w‌ٔ]+)\s+(\d{4})\s*\((?:UTC|یوتی‌سی|یوتی سی)\)", re.I)
KEEP = re.compile(r"عدم بایگانی|بایگانی نشود|بایگانی نکن|do not archive|noarchive|nobots|bots\s*\|", re.I)

def dates(text):
    result = []
    for h,m,d,month,y in DATE.findall(text.translate(DIGITS)):
        try:
            result.append(datetime(int(y), MONTHS[month] if month in MONTHS else MONTHS[month.title()], int(d), int(h), int(m), tzinfo=timezone.utc))
        except (KeyError, ValueError):
            continue
    return sorted(result)

def plan(rows, now=None, page_limit=30, byte_limit=100000):
    if page_limit < 1 or byte_limit < 1:
        raise ValueError("Invalid page limits")
    result = []
    sizes = {}
    def order(row):
        stamps = dates(row["wikitext"])
        return (not bool(stamps), stamps[0] if stamps else datetime.max.replace(tzinfo=timezone.utc))
    for row in sorted(rows, key=order):
        item = dict(row)
        stamps = dates(row["wikitext"])
        item["last_activity"] = stamps[-1].isoformat() if stamps else None
        reasons = []
        if KEEP.search(row["wikitext"]):
            reasons.append("احتمال منع بایگانی")
        category = row["category"]
        if category == "نشان‌ها و تقدیرها":
            reasons.append("وظیفهٔ ۴ مستقل است")
        elif row["review"]:
            category = "گوناگون"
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
    awards = collect(4)
    rows = plan(collect(5, include_legacy=not args.current_only), datetime.now(timezone.utc))
    (out/"archive-plan.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"awards-preview.wiki").write_text("\n\n".join(x["wikitext"]+"\n<small>[[Special:PermanentLink/"+str(x["revision"])+"|منبع]]</small>" for x in awards),encoding="utf-8")
    grouped = {}
    for item in rows:
        if item["status"] == "candidate":
            grouped.setdefault(item["destination"], []).append(item["wikitext"])
    (out/"archive-preview.wiki").write_text("\n\n".join("<!-- مقصد پیشنهادی: "+dest+" -->\n"+"\n\n".join(parts) for dest,parts in grouped.items()),encoding="utf-8")
    report = ["# گزارش آزمایشی", "", f"نشان‌ها: {len(awards)}", f"گفتگوها: {len(rows)}", ""]
    for category,count in Counter(x["category"] for x in rows).items():
        report.append(f"- {category}: {count}")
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
    print("\n".join(report))

if __name__ == "__main__":
    run()

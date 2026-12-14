"""Safe archive planning, version 0.2.1. No wiki writes."""
from datetime import datetime, timezone, timedelta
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

def plan(rows, now, days=30, minimum=5):
    result = []
    for row in rows:
        item = dict(row)
        stamps = dates(row["wikitext"])
        item["last_activity"] = stamps[-1].isoformat() if stamps else None
        reasons = []
        if not stamps: reasons.append("تاریخ نامشخص")
        elif stamps[-1] > now - timedelta(days=days): reasons.append("بحث تازه")
        if len(set(stamps)) < 2: reasons.append("پاسخ تأیید نشده")
        if KEEP.search(row["wikitext"]): reasons.append("احتمال منع بایگانی")
        if row["review"]: reasons.append("موضوع نیازمند بازبینی")
        category = row["category"]
        if category == "نشان‌ها و تقدیرها": reasons.append("وظیفهٔ ۴ مستقل است")
        item["destination"] = f"{SOURCE}/بایگانی/{category}/{stamps[0].year}" if stamps else None
        item["reasons"] = reasons
        result.append(item)
    eligible = sorted((x for x in result if not x["reasons"]), key=lambda x:x["last_activity"])
    for item in eligible[max(0,len(result)-minimum):]:
        item["reasons"].append("حداقل بحث‌های باقی‌مانده")
    for item in result:
        item["status"] = "keep" if item["reasons"] else "candidate"
    return result

def run():
    out = Path("output")
    out.mkdir(exist_ok=True)
    awards = collect(4)
    rows = plan(collect(5), datetime.now(timezone.utc))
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
    report += ["", "دلایل عدم بایگانی (ممکن است هم‌پوشانی داشته باشند):"]
    for reason,count in Counter(r for x in rows for r in x["reasons"]).most_common():
        report.append(f"- {reason}: {count}")
    report.append(f"بحث دارای تاریخ قابل تشخیص: {sum(bool(x['last_activity']) for x in rows)}")
    report += ["",f"نامزد بایگانی: {sum(x['status']=='candidate' for x in rows)}","", "هیچ ویرایشی انجام نشده است."]
    (out/"report.md").write_text("\n".join(report),encoding="utf-8")
    print("\n".join(report))

if __name__ == "__main__":
    run()

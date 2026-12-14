"""Shared Persian discussion evidence helpers."""
import re
import unicodedata
from datetime import datetime, timezone
import mwparserfromhell

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك", "01234567890123456789یک")
def clean(s):
    s = unicodedata.normalize("NFKC", str(s)).translate(DIGITS)
    s = "".join(c for c in s if unicodedata.category(c) not in ("Mn","Cf") or c == "\u200c")
    return re.sub(r"\s+", " ", s.replace("\u200c"," ").replace("_"," ")).strip()

MONTHS = {}
for i, names in enumerate(["ژانویه January","فوریه February","مارس March","آوریل آپریل April","مه می May","ژوئن June","ژوئیه جولای July","اوت آگوست August","سپتامبر September","اکتبر October","نوامبر November","دسامبر December"],1):
    for name in names.split():
        MONTHS[clean(name).lower()] = i
MONTH = "|".join(sorted(MONTHS,key=len,reverse=True))
CLOCK = r"(\d{1,2})\s*:\s*(\d{2})"
DAY = r"(\d{1,2})\s+("+MONTH+r")\s+(\d{4})"
SEP = r"[\s،,]+"
ZONE = r"\s*\((?:UTC|یوتی\s*سی|زمان هماهنگ جهانی)\)"
DATE_A = re.compile(CLOCK+SEP+DAY+ZONE,re.I)
DATE_B = re.compile(DAY+SEP+r"(?:ساعت\s+)?"+CLOCK+ZONE,re.I)

def dates(text):
    text = clean(text)
    result = set()
    for pattern, reverse in [(DATE_A,False),(DATE_B,True)]:
        for match in pattern.findall(text):
            d,month,y,h,m = match if reverse else (match[2],match[3],match[4],match[0],match[1])
            try:
                result.add(datetime(int(y),MONTHS[month.lower()],int(d),int(h),int(m),tzinfo=timezone.utc))
            except ValueError:
                continue
    return sorted(result)

AWARD = r"barnstar|wiki.?award|نشان افتخار|نشان از خودگذشتگی|ستاره افتخار|مدال افتخار|نشان ویکی"
AWARD_TITLE = r"^(?:این (?:نشان|ستاره|مدال)|نشان از خودگذشتگی|نشان افتخار|ستاره افتخار|barnstar)|(?:نشان|ستاره|مدال).{0,35}تقدیم"
TOPICS = {
    "مشکلات فنی": r"پودمان|اسکریپت|جاوااسکریپت|javascript|lua\b|css\b|خطا|باگ|اشتباه یاب|ابرابزار|ویرایشگر نیمه خودکار|ربات|الگو|ویکی داده|کوئری|quarry|pywikibot|مشکل فنی|ابزار",
    "موارد اجرایی": r"مدیریت|قطع دسترسی|بستن حساب|حذف سریع|نظرخواهی|درخواست انتقال|درخواست حذف|واگردانی|سیاست|رهنمود|محافظت|گزارش تخلف|تام\b|وپ\s*:\s*تام|ادغام|سرشناسی|حق تکثیر|گشت زنی|دسترسی|اجماع|ویرایش جنگی|خرابکاری",
    "پرسش و پاسخ": r"پرسش|س[ؤو]ال|چگونه|چطور|راهنمایی|آیا|چرا|میشه|می شود|ممنون می شوم|کمک",
}
def evidence(title, body):
    t = clean(title)
    parsed = mwparserfromhell.parse(body)
    templates = [clean(x.name) for x in parsed.filter_templates()]
    links = [clean(x.title) for x in parsed.filter_wikilinks()]
    files = [x for x in links if re.match(r"^(?:file|image|پرونده|تصویر)\s*:",x,re.I)]
    award_signal = bool(re.search(AWARD_TITLE,t,re.I) or any(re.search(AWARD,x,re.I) for x in templates+files))
    if award_signal:
        return "نشان‌ها و تقدیرها", False, {"award":True}
    # Avoid signatures, user names and punctuation-only evidence in the body.
    visible = clean(parsed.strip_code())
    scores = {}
    for category, pattern in TOPICS.items():
        a = len(set(x.lower() for x in re.findall(pattern,t,re.I)))
        b = len(set(x.lower() for x in re.findall(pattern,visible,re.I)))
        scores[category] = min(3,a)*6 + min(4,b)*2
    if "؟" in t or "?" in t:
        scores["پرسش و پاسخ"] += 1
    ranked = sorted(scores,key=scores.get,reverse=True)
    top = ranked[0]
    if scores[top] < 2:
        return "گوناگون",True,scores
    uncertain = scores[top] < 4 or scores[top]-scores[ranked[1]] < 2
    return top,uncertain,scores

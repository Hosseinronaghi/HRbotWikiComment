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
TOPICS = {
    "مشکلات فنی": r"پودمان|اسکریپت|جاوااسکریپت|javascript|lua\b|css\b|خطا(?:ی|ها)?|باگ|اشتباه یاب|ابرابزار|ویرایشگر نیمه خودکار|ربات(?: ها|رانی)?|الگو(?:ی|ها)?|ویکی داده|کوئری|quarry|pywikibot|مشکل فنی|ابزار",
    "موارد اجرایی": r"حذف زمان دار|هیئت نظارت|انتخابات|مدیریت|قطع دسترسی|بستن حساب|حذف سریع|نظرخواهی|درخواست انتقال|درخواست حذف|واگردانی|سیاست|رهنمود|محافظت|گزارش تخلف|تام\b|وپ\s*:\s*تام|ادغام|سرشناسی|حق تکثیر|گشت زنی|دسترسی|اجماع|ویرایش جنگی|خرابکاری",
    "پرسش و پاسخ": r"مشورت|پرسش|س[ؤو]ال|چگونه|چطور|راهنمایی|آیا|چرا|میشه|می شود|ممنون می شوم|کمک",
}

AWARDS = "نشان‌ها و تقدیرها"
IGNORED = {"nowiki", "pre", "code", "syntaxhighlight", "source", "ref", "blockquote", "q"}
USER_LINK = re.compile(r"^(?:بحث کاربر|کاربر|user(?: talk)?|ویژه:مشارکت ها|special:contributions)\s*[:/]", re.I)


def discussion(text):
    code = mwparserfromhell.parse(text)
    for node in list(code.nodes):
        if isinstance(node, mwparserfromhell.nodes.Heading):
            code.remove(node)
    for node in code.filter_tags():
        if str(node.tag).lower() in IGNORED and code.contains(node):
            code.replace(node, " ")
    for node in code.filter_templates():
        if clean(node.name).lower() in {"نقل قول", "نقل", "quote", "quotation", "پینگ", "ping", "پاسخ به"} and code.contains(node):
            code.replace(node, " ")
    return code


def matches(pattern, value):
    return sorted(set(re.findall(r"(?<!\w)(?:" + pattern + r")(?!\w)", value.lower(), re.I)))


def evidence(title, body):
    t = clean(mwparserfromhell.parse(title).strip_code())
    parsed = discussion(body)
    templates = [clean(x.name) for x in parsed.filter_templates()]
    files = []
    for link in parsed.filter_wikilinks():
        name = clean(link.title)
        if re.match(r"^(?:file|image|پرونده|تصویر)\s*:", name, re.I):
            files.append(name)
        elif not USER_LINK.match(name):
            continue
        if parsed.contains(link):
            parsed.replace(link, " ")
    award_files = [x for x in files if re.search(AWARD, x, re.I)]
    award_templates = [x for x in templates if re.search(AWARD, x, re.I) or
                       re.match(r"^(?:الگو:)?نشان (?!دادن|گذاری)", x)]
    visible = clean(parsed.strip_code())
    gift = re.search(r"(?:نشان|ستاره|مدال).{0,55}(?:تقدیم|اهدا می کنم|برای شما)", visible)
    heading = re.search(r"^(?:این )?(?:نشان|ستاره|مدال)(?: ویژه)? (?:برای شما|تقدیم|افتخار|از خودگذشتگی)|^barnstar\b", t, re.I)
    if award_files or award_templates or heading or gift:
        strong = bool(award_files or award_templates or (heading and (files or gift)))
        return AWARDS, not strong, dict(award=True, files=files, templates=award_templates,
            heading=bool(heading), dedication=bool(gift), confidence="high" if strong else "low")

    scores, hits = {}, {}
    for category, pattern in TOPICS.items():
        a, b = matches(pattern, t), matches(pattern, visible)
        hits[category] = dict(title=a, body=b)
        scores[category] = min(3, len(a))*6 + min(4, len(b))*2
    if "؟" in t or "?" in t:
        scores["پرسش و پاسخ"] += 1
    top, second, _ = sorted(scores, key=scores.get, reverse=True)
    margin = scores[top] - scores[second]
    review = scores[top] < 4 or margin < 2
    return ("گوناگون" if scores[top] < 2 else top), review, dict(
        scores, hits=hits, margin=margin, confidence="low" if review else "high" if margin >= 6 else "medium")

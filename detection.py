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

AWARDS = "نشان‌ها و تقدیرها"
IGNORED = {"nowiki", "pre", "code", "syntaxhighlight", "source", "ref", "blockquote", "q"}
USER_LINK = re.compile(r"^(?:بحث کاربر|کاربر|user(?: talk)?|ویژه:مشارکت ها|special:contributions)\s*[:/]", re.I)


def discussion(text, keep_mentions=False):
    code = mwparserfromhell.parse(text)
    for node in list(code.nodes):
        if isinstance(node, mwparserfromhell.nodes.Heading):
            code.remove(node)
    for node in code.filter_tags():
        if str(node.tag).lower() in IGNORED and code.contains(node):
            code.replace(node, " ")
    suppressed = {"نقل قول", "نقل", "quote", "quotation"}
    if not keep_mentions:
        suppressed.update({"پینگ", "ping", "پاسخ به", "پب", "reply to", "re"})
    for node in code.filter_templates():
        if clean(node.name).lower() in suppressed and code.contains(node):
            code.replace(node, " ")
    return code


def matches(pattern, value):
    return sorted(set(re.findall(r"(?<!\w)(?:" + pattern + r")(?!\w)", value.lower(), re.I)))


# Broad topic, subtopic and distinguishing phrases. Short/generic words are
# intentionally absent: "سلام", "صفحه", "بحث" and "درخواست" are not topics.
RULES = [
    ("اطلاع‌رسانی‌ها", "پیام ربات", r"بهبود مقاله|هشدارهای چک ویکی|ربات:سلام|بر پایه اصول ویرایشی|تمیزکاری رباتیک"),
    ("اطلاع‌رسانی‌ها", "اعلان", r"آگاه سازی بحث|هم اکنون گفتگویی|رایانامه|e-mail|توینکل|تذکر به کاربران|پیام خودکار|اعلان بحث"),
    ("اطلاع‌رسانی‌ها", "دعوت", r"دعوت(?: نامه)?|نظرسنجی|invitation|eligible candidate|you may be eligible|ماه آسیایی|تجربه های شما"),
    ("پیام‌های دوستانه", "هدیه", r"(?:فنجان (?:چای|قهوه)|باقلوا|چیزبرگری|شیرینی|کیک|بستنی|گل) برای شما|ویکی تشکر"),
    ("پیام‌های دوستانه", "مناسبت‌ها", r"نوروز(?:تان|ی)?|سال نو|تبریک|یلدا|تسلیت|زادروز|شادباش|شاد باش|سال جدید"),
    ("پیام‌های دوستانه", "احوالپرسی و قدردانی", r"سپاسگزاری|درود دوباره|حضور دوباره|درد دل|دستگیری فعالان|به یاد شما|آزادی شما|آزادی تان|از مهر|جای شما|خوشحالم|سپاس از تلاش|تشکر و آرزوی|جویای (?:حال|احوال)|خوش برگشتید|خوش آمدید|از بازگشت شما|آرزوی سلامتی|قدمتان مبارک|جای خالی ات|جایتان خالیست|به امید بازگشت|مطایبه|آرزوی آزادی|آزادی خواه|قهرمان وطنم|تقدیم به نماد|خبر دستگیری|ابراز شعف"),
    ("تصاویر و پرونده‌ها", "مجوز و بارگذاری", r"مجوز نگاره|بارگذاری|ویکی انبار|استفاده منصفانه|مالکیت تصویر|مجوز تصویر"),
    ("تصاویر و پرونده‌ها", "درخواست تصویر", r"عکس(?:ی|ها)?|تصویر(?:ی|ها)?|تصاویر|نگاره(?: ها)?|عکسی"),
    ("حذف و نظرخواهی", "بازبینی حذف", r"بازبینی حذف|احیای مقاله|بررسی مجدد (?:صفحه|مقاله)|بازگردانی صفحه|احیای صفحه"),
    ("حذف و نظرخواهی", "حذف و نظرخواهی", r"حذف(?: سریع| زمان دار| شد[ه]?| صفحه| مقاله)?|نبح|نظرخواهی(?: ها)?|هشدار حذف|برچسب حذف|سرشناسی"),
    ("نام‌گذاری و انتقال", "رده‌بندی", r"رده(?: ها| بندی| های| ای| هایی)?|انتقال رده|رده بندی"),
    ("نام‌گذاری و انتقال", "نام‌گذاری", r"نام ?گذاری|قواعد نام|تغییر (?:عنوان|نام|جدایش نام)|تغییر ?مسیر|انتقال(?: مقاله| صفحه)?|ابهام زدایی|ویرگول|جاینام|میان ویکی"),
    ("موارد اجرایی", "اختلاف و رسیدگی", r"جنگ ویرایشی|تهدید|توهین|شکایت|دخالت در صفحه|کاربری گمنام|حذف ویرایش|سه برگردان|میانجیگری|خرابکار(?:ی)?|زاپاس|واگردانی|بازگردانی ویرایش(?:ها| های)?|اخلال|گزارش تخلف|تابلوی اعلانات مدیران|ویرایش جنگی|برگردان|تخلف"),
    ("موارد اجرایی", "مدیریت و دسترسی", r"قطع دسترسی|بستن حساب|مدیریت|انتخابات|هیئت نظارت|محافظت|حفاظت|گشت زنی|دسترسی|مدیران|باز شدن بررسی شد"),
    ("مشکلات فنی", "ربات و ابزار", r"ربات(?: ها|رانی)?|ابزار(?:ها)?|اسکریپت|جاوااسکریپت|javascript|lua|css|pywikibot|کوئری|quarry|ابرابزار|اشتباه یاب|ویرایشگر (?:نیمه )?خودکار|ویکی داده"),
    ("مشکلات فنی", "خطا و الگو", r"مشکل فنی|ویرایش غیرضروری با وخ|رباتیک|قهوه خانه/فنی|پودمان|الگو(?:ی|ها)?|خطا(?:ی|ها)?|باگ|مشکل انتقال رده"),
    ("سیاست‌ها و رهنمودها", "نگارش", r"شیوه نامه|کاما|نقض وپ:زنده|نیم فاصله|نیم خطی|درست نویسی|غلط یاب|املای|تلفظ|دستور خط|اصلاح پیوند"),
    ("سیاست‌ها و رهنمودها", "سیاست و اجماع", r"سیاست(?: ها)?|رهنمود|اجماع|اثبات پذیری|دیدگاه بی طرف|تعارض منافع|جانبداری|حق تکثیر|نزاکت|نام واقعی|خودنوشته|بی طرفی"),
    ("مقاله‌ها", "منابع", r"منبع|منابع(?: معتبر)?|ارجاع دهی|یادکرد|استناد|منبع دهی"),
    ("مقاله‌ها", "ترجمه", r"ترجمه|به فارسی|برگردان فارسی"),
    ("مقاله‌ها", "محتوا و ویرایش", r"علت ویرایش|این ویرایش|خلاصه ویرایش|دیباچه|مرگ های اخیر|ویرایشهای|مقاله(?: ها| ای| ام)?|مقالات|ویرایش (?:صفحه|مقاله|من)|ایجاد (?:صفحه|مقاله)|ساخت (?:صفحه|مقاله)|توسعه مقاله|ادغام|گمخ|گمب|برچسب|محتوای صفحه|صفحه ای (?:به|با) (?:اسم|نام)|مطلب|اصلاح متن"),
    ("پرسش و پاسخ", "درخواست راهنمایی", r"مشورت|چیست|چه کنم|به نظرتان|نحوه|پرسش(?:ی)?|س[ؤو]ال(?:ی)?|چگونه|چطور|راهنمایی|آیا|چرا|میشه|می شود|ممنون می شوم|کمک|همفکری|میز کمک|برای چی|چه ضوابطی"),
]
CATEGORIES = sorted({c for c, _, _ in RULES} | {AWARDS, "گوناگون"})
WEIGHTS = dict(first=35, title=25, structure=20, links=15, replies=5)
SIGNATURE = re.compile("(?:"+DATE_A.pattern+"|"+DATE_B.pattern+")", re.I)


def split_message(text):
    # Split on a real signature, or an indented reply in an unsigned thread.
    normalized = unicodedata.normalize("NFKC", text).translate(DIGITS)
    normalized = "".join(c for c in normalized if unicodedata.category(c) not in ("Mn", "Cf") or c == "\u200c")
    match = SIGNATURE.search(normalized.replace("\u200c", " "))
    if match:
        return normalized[:match.start()], normalized[match.end():]
    parts = re.split(r"\n:+\s*", normalized, maxsplit=1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def visible(code):
    for link in code.filter_wikilinks():
        if (USER_LINK.match(clean(link.title)) or re.match(
                r"^(?:file|image|پرونده|تصویر|وپ|ویکی پدیا|wp|wikipedia)\s*:", clean(link.title), re.I)):
            if code.contains(link):
                code.replace(link, " ")
    return clean(code.strip_code())


def evidence(title, body, aliases=None):
    aliases = aliases or {}
    heading_code = mwparserfromhell.parse(title)
    for link in heading_code.filter_wikilinks():
        if USER_LINK.match(clean(link.title)) and heading_code.contains(link):
            heading_code.replace(link, " ")
    t = clean(heading_code.strip_code(keep_template_params=True))
    first, rest = split_message(str(discussion(body)))
    # A signed closure can precede the original request in archived threads.
    if rest and re.search(r"\{\{\s*بسته(?:\||\})", first) and not re.search(
            r"\w", visible(mwparserfromhell.parse(first))):
        first, rest = split_message(rest)
    code = mwparserfromhell.parse(first)
    templates = [clean(x.name) for x in code.filter_templates()]
    links = [str(x.title).strip().lstrip(":").split("#")[0].strip() for x in code.filter_wikilinks()]
    files = [clean(x) for x in links if re.match(r"^(?:file|image|پرونده|تصویر)\s*:", x, re.I)]
    resolved = {x: aliases[x] for x in links if aliases.get(x)}
    for template in code.filter_templates():
        name = "الگو:" + str(template.name).strip()
        if aliases.get(name):
            resolved[name] = aliases[name]
            templates.append(clean(aliases[name]).split(":", 1)[-1])
    message = visible(code)
    award_files = [x for x in files if re.search(AWARD, x, re.I)]
    award_templates = [x for x in templates if re.search(AWARD, x, re.I) or
                       re.match(r"^(?:الگو:)?نشان (?!دادن|گذاری)", x)]
    gift = re.search(r"(?:نشان|ستاره|مدال).{0,55}(?:تقدیم|اهدا می کنم|برای شما)", message)
    heading = re.search(r"^(?:این )?(?:نشان|ستاره|مدال)(?: ویژه)? (?:برای شما|تقدیم|افتخار|از خودگذشتگی)|^barnstar\b", t, re.I)
    common = dict(first=message[:1000], targets=resolved, files=files, templates=templates)
    if award_files or award_templates or heading or gift:
        strong = bool(award_files or award_templates or (heading and (files or gift)))
        return AWARDS, not strong, dict(common, award=True, subtopic="نشان", heading=bool(heading),
            dedication=bool(gift), confidence="high" if strong else "low",
            reasons=[] if strong else ["شاهد ساختاری نشان یافت نشد"])

    fields = dict(first=message, title=t, structure=" | ".join(templates),
                  links=" | ".join(clean(v).split(":", 1)[-1] for v in resolved.values() if not v.startswith("الگو:")),
                  replies=visible(mwparserfromhell.parse(rest)))
    scores, hits, sub = {}, {}, {}
    for category, label, pattern in RULES:
        found = {key: matches(pattern, value) for key, value in fields.items() if value}
        found = {k: v for k, v in found.items() if v}
        if not found:
            continue
        score = 0
        for key, words in found.items():
            # Generic words alone should not outweigh a specific subject.
            strength = max(0.35 if w in {"مقاله", "مقالات", "می شود", "میشه", "آیا", "الگو", "مطلب"}
                           else 0.6 if w in {"کمک", "چرا", "چگونه", "چطور", "ممنون می شوم", "ربات"}
                           else 1 for w in words)
            score += WEIGHTS[key] * min(1, strength + 0.2*(len(words)-1))
        hits[label] = found
        if score > scores.get(category, 0):
            scores[category], sub[category] = round(score, 2), label
    # Specific requests take precedence over generic context and question words.
    # Record the decision separately so the raw weights remain inspectable.
    intent = None
    for topic, label, pattern, source in INTENTS:
        match = re.search(pattern, source(t, message), re.I)
        if match:
            intent = dict(topic=topic, label=label, phrase=match.group()[:100])
            break
    if intent:
        common["notice"] = intent["topic"] == "اطلاع‌رسانی‌ها"
        return intent["topic"], False, dict(common, scores=scores, hits=hits,
            subtopic=intent["label"], intent=intent, confidence="medium", reasons=[])
    if "پرسش و پاسخ" in scores and any(v >= 21 for k,v in scores.items() if k != "پرسش و پاسخ"):
        scores["پرسش و پاسخ"] = round(scores["پرسش و پاسخ"] * 0.4, 2)
    ranked = sorted(scores, key=scores.get, reverse=True)
    top = ranked[0] if ranked else "گوناگون"
    best = scores.get(top, 0)
    margin = best - (scores[ranked[1]] if len(ranked) > 1 else 0)
    reasons = []
    if best < 15:
        reasons.append("شواهد ناکافی")
    elif margin < 7:
        reasons.append("رقابت چند موضوع")
    confidence = "low" if reasons else "high" if best >= 45 and margin >= 20 else "medium"
    return top, bool(reasons), dict(common, notice=top == "اطلاع‌رسانی‌ها", scores=scores, hits=hits, margin=round(margin, 2),
                                    subtopic=sub.get(top, ""), confidence=confidence, reasons=reasons)


def heading_text(title, message):
    return title


def opening_text(title, message):
    return title + " " + message[:550]


INTENTS = [
    ("موارد اجرایی", "اختلاف و رسیدگی", r"ویرایش من را .{0,55}خنثی کرد|دلیل حذف ویرایش|شکایت ها .{0,50}دستکاری", opening_text),
    ("نام‌گذاری و انتقال", "نام‌گذاری", r"ابهام زدایی باشد|تغییر نام و تغییر مسیر|تغییر مسیر دادم|سرراست کردن تغییرمسیر|انتقال رده براساس", opening_text),
    ("مقاله‌ها", "ترجمه", r"ترجمه و ویرایش کرده|نام لاتین .{0,65}به انگلیسی", opening_text),
    ("مقاله‌ها", "بازبینی پیش‌نویس", r"بازبینی پیش نویس|پیش نویس .{0,180}بازبینی|صفحه تمرین .{0,70}تایید|تذکرات بازنویسی", opening_text),
    ("مقاله‌ها", "منابع", r"منبع این حرف|منبعی که .{0,60}معرفی کنید|سرقت ادبی", opening_text),
    ("مشکلات فنی", "خطا و الگو", r"خطا در ارجاع|الگوهای جدیدی که می سازید", opening_text),
    ("حذف و نظرخواهی", "حذف و بازبینی", r"سرشناس نیست|برچسب سرشناسی|برچسب زمان برای بهبودی|حذف زمان دار بر روی", opening_text),
    ("سیاست‌ها و رهنمودها", "سیاست و اجماع", r"مطالب افتراآمیز|سیاست ها را کامل مطالعه|ارتباط کاری دارم.{0,80}سیاست", opening_text),
    ("پرسش و پاسخ", "درخواست راهنمایی", r"اطلاعاتی در زمینه ویراستاری|آیا شما واقعا", opening_text),
    ("پیام‌های دوستانه", "احوالپرسی و قدردانی", r"به امید آزادی|بمان برای ما|سلام بر تو که|بهترین پیام همان", opening_text),
    ("اطلاع‌رسانی‌ها", "پیام ربات", r"ربات:\s*سلام دوست عزیز|بر پایه اصول ویرایشی ویکی پدیای فارسی نیست|can't read persian", opening_text),
    ("اطلاع‌رسانی‌ها", "دعوت", r"^دعوت ?نامه|^دعوت به شرکت", heading_text),
    ("اطلاع‌رسانی‌ها", "اعلان", r"^مشکل حق تکثیر در پرونده|^پیشنهاد حذف .{0,180}بحثی درباره اینکه|^آگاه سازی بحث|^اعطای دسترسی|^نامزدی .*حذف|^ویکی پدیا:حذف زمان دار|برای مقاله .{1,100}پیشنهاد داده شده است", opening_text),
    ("پیام‌های دوستانه", "قدردانی", r"^تشکر(?: |$)|^درد دل|^تبریک|^جویای احوال", heading_text),
    ("مشکلات فنی", "ربات و ابزار", r"مشکل انتقال رده|باگ عملکرد|خطای ربات|اشکال در ابزار|مشکل ربات", heading_text),
    ("موارد اجرایی", "اختلاف و رسیدگی", r"درخواست میانجیگری|خرابکاری مجدد|نقض سه برگردان|بازگردانی ویرایش|در تام شکایت|جنگ ویرایشی|رسیدگی به یک کاربر", opening_text),
    ("تصاویر و پرونده‌ها", "درخواست تصویر", r"زحمت (?:عکس|تصویر)|(?:عکس|تصویر|نگاره) .{0,70}(?:بذار|بگذار|بارگذاری|بارگذا|آپلود)|(?:عکس|تصویر) گذاشتم|مجوز نگاره|^\(?پرونده[: ]", opening_text),
    ("حذف و نظرخواهی", "حذف و بازبینی", r"درخواست بررسی مجدد (?:مقاله|صفحه)|هشدار حذف|برچسب حذف|علت حذف مقاله|(?:مقاله|صفحه).{0,50}حذف (?:شد|کردید|کرده|گردید)|حذف (?:شدن )?(?:صفحه|مقاله)|نظرخواهی حذف", opening_text),
    ("سیاست‌ها و رهنمودها", "نگارش", r"غلط یاب|نیم فاصله|نیم خطی|کاما صحیح", opening_text),
    ("نام‌گذاری و انتقال", "نام‌گذاری", r"تغییر (?:نام|عنوان) (?:مقاله|صفحه)|درخواست انتقال|قبل از انتقال|برای انتقال|درخواست راهنمایی رده|قواعد نام ?گذاری", opening_text),
    ("مقاله‌ها", "ترجمه", r"ترجمه (?:صفحه|مقاله|مقالات)", heading_text),
]


def structured_gift(title, text):
    """Match a dedicated signed gift, never an incidental word or a reply."""
    noun = r"(?:فنجان (?:قهوه|چای)|باقلوا|چیزبرگری?|شیرینی|کیک|بستنی|گل|دسته گل|کوکی|شکلات|هدیه)"
    if not re.fullmatch(r"(?:(?:این|یک) )?"+noun+r" برای شما[!！.]*", clean(title)):
        return False
    opener = re.split(r"\n[ \t]*(?:[:#]|===)", text, maxsplit=1)[0]
    body = str(discussion(opener))
    first, _ = split_message(body)
    if not dates(body) or not re.search(r"برای شما|تقدیم|بفرمایید", clean(first)):
        return False
    code = mwparserfromhell.parse(first)
    return any(re.match(r"^(?:پرونده|تصویر|file|image):", clean(link.title), re.I)
               for link in code.filter_wikilinks()) or any(
        re.fullmatch(r"(?:الگو:)?"+noun+r"(?: برای شما)?", clean(t.name))
        for t in code.filter_templates())

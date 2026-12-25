"""Task 4 gallery. Keep original award sections byte-for-byte between delimiters."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import re

from detection import dates
from storage import fingerprint
from threads import metadata

VERSION = "<!-- HRBot awards v1 -->"
ITEM = re.compile(r"<!-- HRBot award ([a-f0-9]{64}) -->\n(.*?)\n<!-- /HRBot award -->", re.S)
MONTH = "ژانویه فوریه مارس آوریل مه ژوئن ژوئیه اوت سپتامبر اکتبر نوامبر دسامبر".split()
INK = "#162e46"
GOLD = "#edca84"
LINE = "#d7dfe6"


def fa(number):
    return str(number).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def originals(body):
    matches = ITEM.findall(body)
    if (not matches or len(matches) != body.count("<!-- HRBot award ") or
            len(matches) != body.count("<!-- /HRBot award -->") or
            any(fingerprint(msg) != key for key, msg in matches)):
        raise ValueError("Gallery changed. Check award sections before publishing.")
    return Counter(msg.strip() for _, msg in matches)


def stats(value, label):
    return (f'<div style="flex:1 1 7em;text-align:center;padding:12px 4px;">'
            f'<div style="font-size:165%;font-weight:bold;line-height:1.4;color:{INK}">{fa(value)}</div>'
            f'<div style="color:#52657a;font-size:92%">{label}</div></div>')


def render(rows, owner="Hosseinronaghi"):
    by_year = defaultdict(list)
    authors = set()
    for row in rows:
        meta = row.get("thread") or metadata(row["wikitext"])
        stamps = dates(meta.get("stamp") or "")
        when = stamps[0] if stamps else None
        name = meta.get("author")
        if name and name.casefold() != owner.casefold():
            authors.add(name)
        by_year[when.year if when else 0].append((when, row))
    years = sorted(by_year, reverse=True)
    links = " &nbsp; · &nbsp; ".join(
        f'[[#hr-year-{y}|{fa(y) if y else "بدون تاریخ"}]]' for y in years)
    chunks = [VERSION, "__NOTOC__",
              '<div id="hr-awards" dir="rtl" style="max-width:980px;margin:1em auto;text-align:right;">',
              f'<div style="background:{INK};color:#fff;border-radius:18px 18px 0 0;border-top:4px solid {GOLD};padding:26px 15px;text-align:center;">',
              f'<div style="color:{GOLD};font-size:145%">✦　★　✦</div>',
              '<div style="font-weight:bold;font-size:195%;line-height:1.8">نشان‌های دوستان</div>',
              '<div style="color:#e4edf5">از دوستانی که با این نشان‌ها و پیام‌ها دلگرمم کرده‌اند، سپاسگزارم.</div>',
              '</div>',
              f'<div style="display:flex;flex-wrap:wrap;background:#f6f8fa;border:1px solid {LINE};border-radius:0 0 18px 18px">',
              stats(len(rows),"نشان"), stats(len(authors),"اهداکنندهٔ شناسایی‌شده"),
              stats(sum(bool(y) for y in years),"سال دریافت نشان"), '</div>',
              '<div style="text-align:center;padding:16px 4px">'+links+'</div>']
    for pos, year in enumerate(years):
        group = by_year[year]
        label = fa(year) if year else "بدون تاریخ"
        fold = " mw-collapsed" if pos else ""
        chunks.extend([
            f'<div id="hr-year-{year}" class="mw-collapsible{fold}" style="margin:0 0 14px;border:1px solid {LINE};border-radius:14px;padding:12px;background:#f5f7fa;color:{INK}">',
            f'<div style="border-right:4px solid #ba8736;padding-right:10px;font-size:120%;font-weight:bold">{label}　·　{fa(len(group))} نشان</div>',
            '<div class="mw-collapsible-content">'])
        for when, row in sorted(group, key=lambda pair: pair[0] or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
            day = f"{fa(when.day)} {MONTH[when.month-1]} {fa(year)}" if when else "تاریخ نامشخص"
            msg = row["wikitext"]
            match = re.search(r"\x27{3}(نشان[\w \u200c\u0654\u064e\u0650،‌-]{1,75})\x27{3}", msg)
            caption = (match[1]+"　·　") if match else ""
            chunks.extend([
                f'<div class="mw-collapsible" style="background:white;color:#202122;margin-top:12px;padding:14px;border-radius:12px;border:1px solid {LINE};overflow:auto">',
                f'<div style="color:#705221;font-weight:bold">✦　{caption}{day}</div>',
                '<div class="mw-collapsible-content">',
                f'<!-- HRBot award {fingerprint(msg)} -->', msg, '<!-- /HRBot award -->',
                f'<div style="clear:both;border-top:1px solid {LINE};margin-top:12px;padding-top:8px;font-size:90%">'
                f'[[Special:PermanentLink/{row["revision"]}|مشاهدهٔ نسخهٔ اصلی پیام]]　·　[[#hr-awards|بازگشت به بالا]]</div>',
                '</div></div>'])
        chunks.append('</div></div>')
    chunks.extend([
        '<div style="background:#f6f8fa;color:#37485b;text-align:center;border-radius:12px;padding:14px">',
        f'[[کاربر:{owner}|صفحهٔ کاربری]]　·　[[بحث کاربر:{owner}|صفحهٔ بحث]]　·　[[Special:Contributions/{owner}|مشارکت‌ها]]　·　[[#hr-awards|بالای صفحه]]',
        '</div></div>'])
    return "\n".join(chunks)


def stored(body):
    """Recover original texts and their own permanent links, even after a move."""
    if not body.startswith(VERSION):
        return {}
    originals(body)
    rows = {}
    for item in ITEM.finditer(body):
        key, text = item.groups()
        link = re.match(r'\n<div [^>]+>\[\[Special:PermanentLink/([1-9][0-9]*)\|',
                        body[item.end():])
        if not link or key in rows:
            raise ValueError("Missing award provenance or duplicate award")
        rows[key] = dict(wikitext=text, revision=int(link[1]), fingerprint=key)
    return rows

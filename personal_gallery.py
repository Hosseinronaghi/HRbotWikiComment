"""Public, isolated gallery preview. No login, publication or shared feedback."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from bot import analyze_page, archives, query
from gallery import render
from manual import rendered
from publication import AWARDS, KEEP, require, unsafe
from review import classify_rows
from storage import fingerprint
from wiki_client import Wiki


def validate(name):
    require(re.fullmatch(r"[\w \u200c.\-()،\u064b-\u065f]+", name) and name.strip(),
            "نام کاربری را بدون پیشوند و بدون نشانی صفحه وارد کنید.")
    return name


def build(username, include_archives=True):
    name = validate(username.replace("_"," ").strip())
    record, = query(list="users", ususers=name)["query"]["users"]
    require(record.get("userid"), "این نام کاربری پیدا نشد.")
    owner = validate(record["name"])
    base = "بحث کاربر:"+owner
    pages = [base]
    if include_archives:
        pages.extend(sorted(set(archives(owner))))
    found = {}
    for title in pages:
        require(title == base or title.startswith(base+"/"), "Unexpected archive")
        info, = query(titles=title, prop="info")["query"]["pages"]
        if "missing" in info or "redirect" in info:
            continue
        for row in analyze_page(title)[1]:
            text = row["wikitext"]
            if row["title"] and not unsafe(text) and not KEEP.search(text):
                key = fingerprint(text)
                found.setdefault(key, dict(row, fingerprint=key))
    require(found, "گفتگویی برای بررسی پیدا نشد.")
    with TemporaryDirectory() as tmp:
        rows = classify_rows(list(found.values()),query,Path(tmp)/"isolated.sqlite")
    awards = [r for r in rows if r["category"]==AWARDS and not r["review"]]
    require(awards, "نشان قابل‌تشخیصی پیدا نشد.")
    return dict(title="کاربر:"+owner+"/نشان‌های دوستان",text=render(awards,owner))


def preview(username, include_archives=True):
    from IPython.display import HTML, display
    page = build(username, include_archives)
    print(page["title"])
    wiki = Wiki()
    try:
        expanded = page["text"].replace('class="mw-collapsible mw-collapsed"','class="mw-collapsible"')
        display(HTML(rendered(wiki,dict(page,text=expanded))))
    finally:
        wiki.session.close()
    return page["text"]

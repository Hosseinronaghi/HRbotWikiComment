"""Responsive, skin-aware archive pages. Never restyle stored record text."""
from page_header import fa, masthead

ARCHIVE = ("#14665e", "#98e4d1", "بایگانی موضوعی گفتگوها")
INDEX = ("#29466c", "#b2d6fc", "مشارکت در گفتگوها")
START = "<!-- HRBot records start -->"
END = "<!-- HRBot records end -->"
LINE = "var(--border-color-subtle,#c8ccd1)"
SURFACE = "var(--background-color-neutral-subtle,#f8f9fa)"
TEXT = "var(--color-base,#202122)"


def banner(theme, title, subtitle):
    ink, accent, label = theme
    return (f'<div dir="rtl" style="background:{ink};color:#fff;padding:1.15em 1.5em;'
            'border-radius:14px;margin:0 0 1em;line-height:1.7">'
            f'<div style="color:{accent};font-size:90%;font-weight:bold">{label}</div>'
            f'<div style="font-size:155%;font-weight:bold;margin:.12em 0">{title}</div>'
            f'<div style="font-size:94%">{subtitle}</div></div>')


def overview(theme, groups, root, edits=None):
    total = sum(sum(counts.values()) for counts in groups.values())
    pages = sum(map(len, groups.values()))
    noun = "گفتگو" if theme == ARCHIVE else "گروه گفتگو"
    stats = [(total, noun), (len(groups),"دسته"), (pages,"صفحه")]
    if edits is not None:
        stats.append((edits,"ویرایش"))
    description = (
        "اینجا می‌توانید متن کامل پیام‌های صفحهٔ بحث من و پاسخ‌هایشان را به تفکیک موضوع بخوانید. "
        "برای دیدن شمارهٔ صفحه‌ها، دستهٔ دلخواهتان را باز کنید."
        if theme == ARCHIVE else
        "اینجا می‌توانید مشارکت‌های من در گفتگوهای ویکی‌پدیا را به تفکیک محل گفتگو دنبال کنید. "
        "عنوان هر گفتگو به نسخهٔ ثبت‌شدهٔ صفحه و شمارهٔ هر ویرایش به تفاوت آن با نسخهٔ قبلی پیوند دارد."
    )
    out = ["__NOTOC__", masthead(theme[2], stats),
           f'<div dir="rtl" style="text-align:center;line-height:1.9;max-width:48em;margin:0 auto 1em">{description}</div>',
           '<div dir="rtl" style="display:flex;flex-wrap:wrap;gap:1em;margin:1em 0">']
    for cat, counts in sorted(groups.items(), key=lambda pair: (-sum(pair[1].values()),pair[0])):
        dest = f"{root}/{cat}"
        count = sum(counts.values())
        out.append(f'<div class="mw-collapsible mw-collapsed" style="flex:1 1 16em;min-width:0;border:1px solid {LINE};'
                   f'border-radius:12px;padding:1em;color:{TEXT};overflow-wrap:anywhere">'
                   '<div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:.5em">'
                   f'<strong style="font-size:112%">[[{dest}/{min(counts)}|{cat}]]</strong>'
                   f'<span style="font-size:90%">{fa(count)} {noun}</span></div>')
        if counts:
            chips = "".join(f'<span style="background:{SURFACE};padding:.2em .65em;border-radius:6px">'
                            f'[[{dest}/{n}|{fa(n)}]]</span>' for n in sorted(counts))
            out.append('<div class="mw-collapsible-content"><div style="display:flex;flex-wrap:wrap;gap:.45em;margin-top:.8em">'+chips+'</div></div>')
        out.append("</div>")
    out.append("</div>")
    return "\n".join(out)


def navigation(home, root, cat, n, nums):
    i = nums.index(n)
    links = [f"[[{home}|همهٔ دسته‌ها]]"]
    if i:
        links.append(f"[[{root}/{cat}/{nums[i-1]}|صفحهٔ قبل]]")
    links.extend(f"<strong>{fa(k)}</strong>" if k == n else f"[[{root}/{cat}/{k}|{fa(k)}]]"
                 for k in nums)
    if i+1 < len(nums):
        links.append(f"[[{root}/{cat}/{nums[i+1]}|صفحهٔ بعد]]")
    return (f'<div dir="rtl" style="text-align:center;background:{SURFACE};color:{TEXT};'
            'padding:.65em;border-radius:9px;margin:1em 0">'+"　·　".join(links)+"</div>")


def archive_page(home, root, cat, n, nums, body, count):
    nav = navigation(home,root,cat,n,nums)
    return "\n".join([banner(ARCHIVE,cat,f"{fa(count)} گفتگو"),
                      nav, '<div class="mw-collapsible"><strong>متن گفتگوها</strong>',
                      '<div class="mw-collapsible-content">', "__TOC__" if count > 1 else "",
                      START,body,END,"</div></div>",nav])

def records(body):
    if START not in body and END not in body:
        return body
    if body.count(START)!=1 or body.count(END)!=1 or body.index(START)>body.index(END):
        raise ValueError("Invalid archive layout")
    left, tail = body.split(START)
    data, right = tail.split(END)
    if "<!-- HRBot item " in left+right:
        raise ValueError("Archive item outside records")
    return data.strip("\n")


def index_page(home, cat, n, nums, body):
    nav = navigation(home,home,cat,n,nums)
    return "\n".join(["__NOTOC__",banner(INDEX,cat,"تاریخ‌ها به وقت جهانی"),
                      nav, '<div class="mw-collapsible"><strong>فهرست مشارکت‌ها</strong>',
                      '<div class="mw-collapsible-content" dir="rtl" style="overflow-x:auto;border-radius:10px">',
                      '{| class="wikitable sortable" style="width:100%;margin:0;text-align:right;line-height:1.9"',
                      '! گفتگو و موضوع !! تاریخ !! class="unsortable" | تفاوت نسخه‌ها',body,'|}', '</div></div>',nav])


def talk_header(original, awards, archive, index):
    start, end = "<!-- HRBot links start -->", "<!-- HRBot links end -->"
    links = [f'<div style="flex:1 1 9em;text-align:center;padding:.5em .7em;'
             f'background:{SURFACE};border:1px solid {LINE};border-radius:10px">'
             f'[[{page}|{label}]]</div>'
             for page, label in ((awards,"نشان‌های دوستان"),(archive,"نمایهٔ موضوعی"),(index,INDEX[2]))]
    block = (start+'\n<div dir="rtl" style="display:flex;flex-wrap:wrap;gap:.5em;margin:.6em 0">'
             + "".join(links) + "</div>\n" + end)
    if start not in original and end not in original:
        return block+"\n"+original
    legacy = block.replace(f"[[{index}|{INDEX[2]}]]", f"[[{index}|گفتگوها]]")
    if original.count(start) == original.count(end) == 1 and original.startswith(legacy):
        return block + original[len(legacy):]
    if not original.startswith(block) or original.count(start)!=1 or original.count(end)!=1:
        raise ValueError("Modified talk navigation. Review manually.")
    return original

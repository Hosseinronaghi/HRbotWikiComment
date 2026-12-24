"""Independent visual layouts for the discussion archive and contribution index."""
from gallery import fa

ARCHIVE = ("#124e4a", "#e2bb73", "بایگانی موضوعی گفتگوها")
INDEX = ("#233959", "#9fd8e5", "نمایهٔ مشارکت در گفتگوها")
START = "<!-- HRBot records start -->"
END = "<!-- HRBot records end -->"


def banner(theme, title, subtitle):
    ink, accent, _ = theme
    return (f'<div dir="rtl" style="background:{ink};color:white;border-radius:16px;'
            f'border-right:6px solid {accent};padding:19px 22px;margin:0 0 12px;">'
            f'<div style="font-weight:bold;font-size:155%">{title}</div>'
            f'<div style="margin-top:5px;color:#f2f5fa">{subtitle}</div></div>')


def overview(theme, groups, root, edits=None):
    total = sum(sum(counts.values()) for counts in groups.values())
    pages = sum(map(len, groups.values()))
    noun = "گفتگو" if theme == ARCHIVE else "گروه گفتگو"
    info = f"{fa(total)} {noun}　·　{fa(len(groups))} دسته　·　{fa(pages)} صفحه"
    if edits is not None:
        info += f"　·　{fa(edits)} ویرایش در نمایه"
    intro = ("برای خواندن متن هر گفتگو و پاسخ‌های آن، شمارهٔ صفحه را انتخاب کنید."
             if theme == ARCHIVE else
             "عنوان هر مدخل به نسخهٔ ثبت‌شده و شماره‌های ویرایش به تفاوت نسخه‌ها پیوند دارند. موارد نامطمئن مشخص شده‌اند.")
    out = [banner(theme, theme[2], info), intro,
           '<div dir="rtl" style="display:flex;flex-wrap:wrap;gap:12px;margin:15px 0">']
    for cat, counts in sorted(groups.items(), key=lambda pair: (-sum(pair[1].values()),pair[0])):
        dest = f"{root}/{cat}"
        out.append(f'<div style="flex:1 1 230px;border:1px solid #acbbc4;border-top:4px solid {theme[0]};'
                   f'border-radius:12px;padding:14px;background:#f8fafb;color:#273949">'
                   f'<div style="font-size:115%;font-weight:bold">[[{dest}/{min(counts)}|{cat}]]</div>'
                   f'<div style="padding:6px 0">{fa(sum(counts.values()))} {noun}</div>')
        out.append(" · ".join(f"[[{dest}/{n}|صفحهٔ {fa(n)}]]" for n in sorted(counts)))
        out.append("</div>")
    out.append("</div>")
    return "\n".join(out)


def navigation(home, root, cat, n, nums):
    i = nums.index(n)
    links = [f"[[{home}|همهٔ دسته‌ها]]"]
    if i:
        links.append(f"[[{root}/{cat}/{nums[i-1]}|صفحهٔ قبل]]")
    links.append(f"صفحهٔ {fa(n)}")
    if i+1 < len(nums):
        links.append(f"[[{root}/{cat}/{nums[i+1]}|صفحهٔ بعد]]")
    return '<div dir="rtl" style="text-align:center;margin:12px 0">'+"　·　".join(links)+"</div>"


def archive_page(home, root, cat, n, nums, body, count):
    nav = navigation(home,root,cat,n,nums)
    return "\n".join([banner(ARCHIVE,cat,f"بایگانی موضوعی　·　{fa(count)} گفتگو"),
                      nav,START,body,END,nav])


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
    return "\n".join(["__NOTOC__",banner(INDEX,cat,"نمایهٔ مشارکت‌ها　·　تاریخ‌ها به وقت جهانی"),
                      nav, '<div style="overflow:auto">',
                      '{| class="wikitable" style="width:100%;text-align:right"',
                      '! گفتگو و موضوع !! تاریخ !! تفاوت نسخه‌ها',body,'|}', '</div>',nav])

"""One wiki-safe RTL masthead for all three HRBot landing pages."""
MARKER = "<!-- HRBot masthead v1 -->"


def fa(number):
    return str(number).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def masthead(title, metrics):
    stats = "".join(
        '<div style="flex:1 1 7em;padding:.35em .6em">'
        f'<div style="font-size:145%;font-weight:bold;line-height:1.35">{fa(value)}</div>'
        f'<div style="font-size:90%;color:#d8e6ee">{label}</div></div>'
        for value, label in metrics)
    return (MARKER+'\n<div dir="rtl" style="background:#162e46;color:#fff;text-align:center;'
            'border-top:4px solid #edca84;border-radius:16px;padding:1.1em 1em;margin:0 0 1em">'
            '<div style="color:#edca84;font-size:115%">✦　★　✦</div>'
            f'<div style="font-size:165%;font-weight:bold;line-height:1.7">{title}</div>'
            '<div style="display:flex;flex-wrap:wrap;border-top:1px solid #466079;'
            'margin-top:.7em;padding-top:.45em">'+stats+'</div></div>')

"""One wiki-safe RTL masthead for all three HRBot landing pages."""
MARKER = "<!-- HRBot masthead v2 -->"
SURFACE = "var(--background-color-neutral-subtle,#f5f7fa)"
LINE = "var(--border-color-subtle,#c8ccd1)"
TEXT = "var(--color-base,#202122)"
MUTED = "var(--color-subtle,#54595d)"


def fa(number):
    return str(number).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def masthead(title, description, metrics):
    stats = "".join(
        '<div style="flex:1 1 7em;padding:.25em .6em">'
        f'<div style="font-size:135%;font-weight:bold;line-height:1.4">{fa(value)}</div>'
        f'<div style="font-size:90%;color:{MUTED}">{label}</div></div>'
        for value, label in metrics)
    return (MARKER+f'\n<div dir="rtl" style="background:{SURFACE};color:{TEXT};text-align:center;'
            f'border:1px solid {LINE};border-radius:14px;padding:1.1em 1em .8em;margin:0 0 1em">'
            f'<div style="font-size:150%;font-weight:bold;line-height:1.7">{title}</div>'
            f'<div style="color:{MUTED};line-height:1.9;max-width:48em;margin:.25em auto .85em">{description}</div>'
            f'<div style="display:flex;flex-wrap:wrap;border-top:1px solid {LINE};'
            'padding-top:.6em">'+stats+'</div></div>')

"""One wiki-safe RTL masthead for all three HRBot landing pages."""
MARKER = "<!-- HRBot masthead v3 -->"
SURFACE = "#E3EDF7"
LINE = "#C2D3E5"
TEXT = "#243B53"
DESCRIPTION = "#455A70"
NUMBER = "#315C89"
DIVIDER = "#C8D8E8"
MUTED = "var(--color-subtle,#54595d)"


def fa(number):
    return str(number).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def masthead(title, description, metrics):
    stats = "".join(
        '<div style="flex:1 1 7em;padding:.25em .6em">'
        f'<div style="color:{NUMBER};font-size:135%;font-weight:bold;line-height:1.4">{fa(value)}</div>'
        f'<div style="font-size:90%;color:{DESCRIPTION}">{label}</div></div>'
        for value, label in metrics)
    return (MARKER+f'\n<div dir="rtl" style="background:{SURFACE};color:{TEXT};text-align:center;'
            f'border:1px solid {LINE};border-radius:14px;padding:1.1em 1em .8em;margin:0 0 1em">'
            f'<div style="font-size:150%;font-weight:bold;line-height:1.7">{title}</div>'
            f'<div style="color:{DESCRIPTION};line-height:1.9;max-width:48em;margin:.25em auto .85em">{description}</div>'
            f'<div style="display:flex;flex-wrap:wrap;border-top:1px solid {DIVIDER};'
            'padding-top:.6em">'+stats+'</div></div>')

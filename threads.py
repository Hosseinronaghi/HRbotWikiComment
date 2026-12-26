"""Conservative discussion metadata. Missing signatures stay unattributed."""
import re
import html
import mwparserfromhell as mw
from detection import clean, discussion, SIGNATURE, dates, split_message
from storage import fingerprint, archive_root

USER = re.compile(r"\[\[\s*:?(?:کاربر:|بحث کاربر:|user(?: talk)?:|(?:special|ویژه):(?:contributions|مشارکت ها)/)([^|\]#/]+)(?:(?!\]\]).)*\]\]", re.I)
PING = re.compile(r"\{\{(?:پینگ|پب|پاسخ به|ping|reply to|re)\s*\|([^{}]+)\}\}", re.I)
OWNER = re.compile(r"^(?:بحث کاربر|user talk):([^/]+)", re.I)


def signatures(text):
    value = clean(html.unescape(str(discussion(text))))
    last = 0
    for stamp in SIGNATURE.finditer(value):
        prefix = value[last:stamp.start()]
        last = stamp.end()
        if not dates(stamp.group()):
            continue
        links = list(USER.finditer(prefix))
        author = None
        if links:
            tail = prefix[links[-1].end():]
            # Do not attribute ordinary mentions separated from a timestamp by prose.
            tail = re.sub(r"<[^>]*>|\{\{[^{}]*\}\}|«[^»]+»", "", tail)
            tail = re.sub(r"\d{1,2} (?:فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند) \d{4}(?:،? ساعت \d{1,2}:\d{2} *\(ایران\))?", "", tail)
            if not re.search(r"\w", tail):
                author = links[-1][1].strip()
        yield author, stamp.group(), prefix


def metadata(text, page=""):
    code = mw.parse(text)
    children = [dict(level=h.level, title=clean(h.title.strip_code()))
                for h in code.filter_headings(recursive=False) if h.level > 2]
    names = {clean(t.name).lower() for t in discussion(text).filter_templates(recursive=False)}
    start = names & {"بسته", "بسته شد", "archive top", "closed", "discussion top"}
    end = names & {"پایان بسته", "archive bottom", "discussion bottom"}
    closure = "closed" if start and end else "possible" if start or end else "unknown"
    if start:
        # A closer may have placed their signature above the actual opening.
        head, rest = split_message(str(discussion(text)))
        if rest and not re.search(r"\w", clean(mw.parse(USER.sub("", head)).strip_code())):
            text = rest
    first = next(signatures(text), None)
    author = first[0] if first else None
    opening = first[2] if first else clean(split_message(text)[0])
    recipients = set()
    raw_opening = split_message(str(discussion(text, keep_mentions=True)))[0]
    for ping in PING.finditer(clean(raw_opening)):
        recipients.update(n.strip() for n in ping[1].split("|") if n.strip() and "=" not in n)
    mention = re.match(r"^[:*# ]*@?\s*"+USER.pattern, opening, re.I)
    if mention and re.match(r"\s*[:،,]", opening[mention.end():]):
        recipients.add(mention[1].strip())
    recipients.discard(author)
    recipients = {n for n in recipients if not re.search(r"[\[\]{}<>]",n)}
    owner = OWNER.match(clean(page))
    return dict(author=author, stamp=first[1] if first else None, recipients=sorted(recipients),
                page_owner=owner[1] if owner else None, closure=closure, children=children)


def participation(added, removed):
    # A moved or re-formatted signature is not evidence of a new comment.
    new = "\n".join(added)
    old = "\n".join(removed)
    prior = {d for d in dates(old)}
    signed = [(name, stamp) for name, stamp, _ in signatures(new)
              if name and not prior.intersection(dates(stamp))] if dates(new) else []
    return dict(signers=sorted({n for n, _ in signed}),
                signed_minutes=[(n,d.isoformat()[:16]) for n,s in signed for d in dates(s)],
                added=len(added), removed=len(removed),
                added_hash=fingerprint(new) if new.strip() else None,
                removed_hash=fingerprint(old) if old.strip() else None)


def role(change, edit):
    if not change:
        return "unchecked"
    if change.get("hidden"):
        return "hidden"
    user = clean(edit.get("user") or "Hosseinronaghi").casefold()
    if any(n.casefold() == user and t == edit["timestamp"][:16] for n,t in change["signed_minutes"]):
        return "signed-contribution"
    if change["signers"]:
        return "unverified-signature"
    return "no-new-signature" if change["added"] else "removal-or-empty"


def location_key(text, signed):
    if not signed["author"] or not signed["stamp"]:
        return None
    opening = split_message(str(discussion(text)))[0]
    if len(clean(opening)) < 25:
        return None
    return fingerprint(clean(opening) + signed["stamp"])


def movements(rows, previous):
    current = {}
    for row in rows:
        key = location_key(row["wikitext"], row["thread"])
        if not key:
            continue
        current.setdefault(key, []).extend(dict(page=o["source"], title=row["title"]) for o in row["origins"])
    changes = []
    for key, items in current.items():
        past = previous.get(key, [])
        pages = {v["page"] for v in items}
        if len(past) == len(items) == 1 and past[0]["page"] not in pages:
            if archive_root(past[0]["page"]) == archive_root(items[0]["page"]):
                changes.append(dict(kind="possible-move", previous=past[0], current=items[0]))
        elif len(pages)>1:
            changes.append(dict(kind="multiple-locations", locations=items))
    return current, changes

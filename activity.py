"""Conservative inactivity checks on the live, original talk page."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from bot import sections, SOURCE
from storage import fingerprint
from publication import require
from threads import signatures
from archive_requests import OWNER
from detection import clean, discussion, SIGNATURE
import html
import re


def waiting_days(text):
    """Treat an unsigned follow-up or ambiguous last signature as unanswered."""
    people = list(signatures(text))
    if len(people) < 2 or people[-1][0] != OWNER:
        return 60
    plain = clean(html.unescape(str(discussion(text))))
    stamps = list(SIGNATURE.finditer(plain))
    if not stamps or len(stamps) != len(people):
        return 60
    tail = plain[stamps[-1].end():]
    return 60 if re.search(r"\w", tail) else 30


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "Missing time zone")
    return dt


def inactive(wiki, rows, now=None, days=30):
    """Require one intact copy in every revision back to the requested boundary."""
    if not rows:
        return set()
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    possible = {r["fingerprint"] for r in rows if not r.get("last_activity")
                or instant(r["last_activity"]) <= cutoff}
    expected = rows[0]["revision"]
    require(all(r["revision"] == expected for r in rows), "Mixed source revisions")
    more = {}
    seen = set()
    while possible:
        data = wiki.call(titles=SOURCE, prop="revisions", rvslots="main",
                         rvprop="ids|timestamp|content", rvdir="older", rvlimit=10, **more)
        page, = data["query"]["pages"]
        require(page["title"] == SOURCE, "Wrong history")
        revisions = page.get("revisions", [])
        if not revisions:
            break
        for rev in revisions:
            rid = rev["revid"]
            require(rid not in seen and rid == expected, "Source changed or revision gap")
            seen.add(rid)
            expected = rev["parentid"]
            body = rev.get("slots", {}).get("main", {}).get("content")
            if body is None or "texthidden" in rev:
                print("Unreadable revision. Keeping all non-award discussions.")
                return set()
            counts = Counter(fingerprint(text) for title, text in sections(body) if title)
            possible = {key for key in possible if counts[key] == 1}
            if not possible or instant(rev["timestamp"]) <= cutoff:
                return possible
        more = data.get("continue")
        if not more:
            break
    return set()

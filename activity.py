"""Conservative inactivity checks on the live, original talk page."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from bot import sections, SOURCE
from storage import fingerprint
from publication import require


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "Missing time zone")
    return dt


def inactive(wiki, rows, now=None):
    """Require one intact copy in every revision back to the 30-day boundary."""
    if not rows:
        return set()
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=30)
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

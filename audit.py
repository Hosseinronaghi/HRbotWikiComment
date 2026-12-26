"""Reconcile read-only previews with their source revisions."""
from collections import Counter, defaultdict
from datetime import datetime
import json
import re
from detection import clean, dates, discussion, AWARDS
from storage import fingerprint, archive_root


def save(out, name, data):
    out.mkdir(exist_ok=True, parents=True)
    (out/name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def audit_index(edits, rows, excluded, out):
    source = {e["revid"]: e for e in edits}
    accounted = Counter(r for row in rows for r in row["revisions"])
    accounted.update(e["revid"] for e in excluded)
    if set(accounted) != set(source) or any(v != 1 for v in accounted.values()):
        raise ValueError("Missing or repeated revision in index and exclusions")
    from batch import cached
    from threads import role
    changes_by_rev = cached()
    audits = []
    for item in excluded:
        rev = item["revid"]
        edit = source[rev]
        summary = clean(edit.get("comment") or "")
        reason = item["reason"]
        flags = []
        if summary.startswith("/*") and reason != "code":
            flags.append("section-summary")
        if reason in {"cleanup", "blanking", "board-maintenance", "request-list"}:
            flags.append("possible-discussion")
        if reason == "probable-archive-copy":
            partner = source.get(item.get("source_revision"))
            if not partner:
                flags.append("missing-partner")
            else:
                def stamp(row):
                    return datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                delay = (stamp(partner)-stamp(edit)).total_seconds()
                if not 0 <= delay <= 15 or archive_root(edit["title"]) != clean(partner["title"]):
                    flags.append("inconsistent-transfer")
                flags.append("time-match-only")
        if reason == "move" and not re.search(r"را (?:بدون برجای گذاشتن تغییرمسیر )?به .*?(?:منتقل کرد|تغییر ?نام داد)", summary):
            flags.append("weak-move-summary")
        change = changes_by_rev.get(rev)
        participation = role(change, edit)
        verdict = "pending" if flags else "rule"
        if change and flags:
            verdict = "needs-review"
            other = changes_by_rev.get(item.get("source_revision"))
            if change.get("hidden") or (other and other.get("hidden")):
                verdict = "hidden"
            elif other and change["added_hash"] and change["added_hash"] == other["removed_hash"]:
                verdict = "matching-transfer"
            elif participation == "signed-contribution":
                verdict = "possible-comment"
            elif participation == "removal-or-empty":
                verdict = "no-addition"
        audits.append(dict(item, summary=summary, flags=flags, timestamp=edit["timestamp"],
                           participation=participation, verdict=verdict,
                           diff=f"https://fa.wikipedia.org/wiki/Special:Diff/{rev}"))
    unknown, changes = [], []
    for row in rows:
        for detail in row["details"]:
            rev = detail["revid"]
            record = dict(detail, page=row["title"], diff=f"https://fa.wikipedia.org/wiki/Special:Diff/{rev}")
            if not row["section"]:
                unknown.append(record)
            if detail.get("renamed") or detail.get("archive_method") or detail.get("archive_candidates"):
                changes.append(record)
    save(out, "unknown.json", unknown)
    save(out, "changes.json", changes)
    save(out, "excluded-audit.json", audits)
    save(out, "recheck.json", [e for e in audits if e["flags"]])
    return dict(recheck=Counter(e["verdict"] for e in audits if e["flags"]), unknown_reasons=Counter(d["kind"] for d in unknown),
                excluded_review=sum(bool(e["flags"]) for e in audits),
                accounted=len(accounted), renamed=sum(bool(d.get("renamed")) for d in changes))


def archive_audit(rows, out):
    # Repeated headings are common, especially for awards. Require signed text.
    bodies = defaultdict(list)
    for row in rows:
        raw = row["wikitext"]
        body = re.sub(r"^==[^\n]*?==[ \t]*\n", "", raw, count=1)
        if dates(discussion(body).strip_code()) and len(body.strip()) >= 60:
            bodies[fingerprint(body)].append(row)
    report = []
    for group in bodies.values():
        pages = {o["source"] for r in group for o in r["origins"]}
        titles = {r["title"] for r in group}
        if len(pages) < 2 and len(titles) < 2:
            continue
        report.append(dict(pages=sorted(pages), titles=sorted(titles),
                           renamed_candidate=len(titles)>1,
                           ids=[r["fingerprint"] for r in group]))
    save(out, "archive-matches.json", report)
    save(out, "award-audit.json", [
        dict(title=r["title"], source=r["source"], id=r["fingerprint"], category=r["category"],
             review=r["review"], evidence=r["evidence"])
        for r in rows if r["category"] == AWARDS or r["subtopic"] == "هدیه"
        or r.get("predicted") == AWARDS])
    return len(report)


def compare_index(out, rows, excluded, limit):
    """Compare only runs with the same scope and only revisions present in both."""
    if limit:
        return
    baseline = out/"baseline-index.json"
    if not baseline.exists():
        if not (out/"index.json").exists() or not (out/"excluded.json").exists():
            return
        previous = json.loads((out/"index.json").read_text(encoding="utf-8"))
        removed = json.loads((out/"excluded.json").read_text(encoding="utf-8"))
        save(out, baseline.name, dict(
            unknown=[rev for row in previous if not row["section"] for rev in row["revisions"]],
            excluded=[e["revid"] for e in removed]))
    old = json.loads(baseline.read_text(encoding="utf-8"))
    status = {rev: "resolved" if r["section"] else "unknown" for r in rows for rev in r["revisions"]}
    status.update({r["revid"]: "excluded" for r in excluded})
    changes = {key: Counter(status.get(rev, "not-in-run") for rev in ids) for key, ids in old.items()}
    save(out, "comparison.json", changes)


def compare_topics(rows, out):
    baseline = out/"baseline-review.json"
    if not baseline.exists():
        previous = out/"topics-review.json"
        if not previous.exists():
            return
        old = json.loads(previous.read_text(encoding="utf-8"))
        save(out, baseline.name, [row["fingerprint"] for row in old])
    ids = set(json.loads(baseline.read_text(encoding="utf-8")))
    found = {r["fingerprint"]: r for r in rows}
    result = []
    for key in sorted(ids):
        row = found.get(key)
        if row is None:
            result.append(dict(id=key, status="not-in-run"))
        else:
            result.append(dict(id=key, title=row["title"], status="review" if row["review"] else "classified",
                               topic=row["suggested_category"], subtopic=row["subtopic"],
                               reasons=row["evidence"]["reasons"]))
    save(out, "topic-comparison.json", result)

"""Resolve changed sections from public revision pairs, with resumable cache."""
import requests
import difflib
from contextlib import closing
import json
from collections import Counter
import mwparserfromhell
import sqlite3
import time
import re
from bot import query
from detection import clean, dates
from storage import fingerprint
from threads import participation, metadata

def section_map(text):
    # Only actual top-level heading nodes can change the section path.
    stack, paths, counts = [], [""], Counter()
    for node in mwparserfromhell.parse(text).nodes:
        if isinstance(node, mwparserfromhell.nodes.Heading):
            while stack and stack[-1][0] >= node.level:
                stack.pop()
            stack.append((node.level, clean(node.title.strip_code())))
            paths[-1] = " / ".join(name for _, name in stack)
            counts[paths[-1]] += 1
        paths.extend([paths[-1]] * str(node).count("\n"))
    return paths, counts


def section_changes(old, new):
    a, b = old.splitlines(), new.splitlines()
    ah, ac = section_map(old)
    bh, bc = section_map(new)
    before, after = set(), set()
    added, removed = [], []
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            for lines, paths, start, end, names, changes in (
                (a, ah, i, j, before, removed), (b, bh, k, l, after, added)
            ):
                for n in range(start, end):
                    if lines[n].strip():
                        names.add(paths[n])
                        changes.append(lines[n].strip())
    found = before | after
    duplicate = any(max(ac[name], bc[name]) > 1 for name in found)
    if duplicate:
        found.add("")
    return sorted(found), before, after, duplicate, added, removed


def changed_sections(old, new):
    return section_changes(old, new)[0]


def reason(names):
    if not names:
        return "unchanged"
    if names == [""]:
        return "outside-heading"
    if "" in names:
        return "lead-or-duplicate"
    return "multiple" if len(names) > 1 else "single"


def rename(old, new, before, after):
    if len(before) != 1 or len(after) != 1 or before == after:
        return None
    previous, current = next(iter(before)), next(iter(after))
    if not previous or not current:
        return None
    # Require both a unique heading replacement and an unchanged nonempty body.
    def extract(text, name, other):
        paths, counts = section_map(text)
        if counts[name] != 1 or counts[other]:
            return ""
        lines = [line for path, line in zip(paths, text.split("\n")) if path == name]
        return "\n".join(lines[1:]).strip()
    body = extract(old, previous, current)
    if body and body == extract(new, current, previous):
        return dict(previous=previous, current=current)
    return None


def revision_pair(revid, parentid):
    ids = str(revid) + ("|"+str(parentid) if parentid else "")
    data = query(revids=ids,prop="revisions",rvprop="ids|content",rvslots="main")
    texts = {}
    for page in data["query"]["pages"]:
        for rev in page.get("revisions",[]):
            content = rev.get("slots",{}).get("main",{}).get("content")
            if content is not None:
                texts[rev["revid"]] = content
    return (texts[parentid] if parentid else "", texts[revid])

def inspect_pair(old, new):
    candidates, before, after, duplicate, added, removed = section_changes(old, new)
    kind = reason(candidates)
    if duplicate:
        kind = "duplicate-heading"
    elif kind == "lead-or-duplicate":
        kind = "lead-and-section"
    result = dict(candidates=candidates, kind=kind, before=sorted(before), after=sorted(after))
    result["diagnosed"] = True
    result["change"] = participation(added, removed)
    if kind == "outside-heading" and result["change"]["signers"]:
        result["lead_text"] = "\n".join(added)[:4000]
    changed = added + removed
    if changed and all(re.fullmatch(r"\*\s*(?:\[\[.+?\]\]\s*[>←]\s*\[\[.+?\]\]|[^@]+@[^@]+)", line)
                       and not dates(line) for line in changed):
        result["batch_requests"] = len(changed)
    if changed and all(re.fullmatch(r"\[\[(?:رده|Category):[^\]]+\]\]", line, re.I) for line in changed):
        result["excluded"] = "category-only"
    if kind == "multiple":
        renamed = rename(old, new, before, after)
        if renamed:
            result.update(kind="renamed", renamed=renamed)
            candidates = [renamed["current"]]
    if kind == "outside-heading":
        result["has_headings"] = bool(section_map(new)[1] or section_map(old)[1])
    if re.fullmatch(r"\s*#(?:redirect|تغییر[\s‌]*مسیر)\s*\[\[[^\n]+?\]\]\s*", new, re.I):
        result["excluded"] = "redirect"
    elif old.strip() and not new.strip():
        result["excluded"] = "blanking"
    elif old.split() == new.split():
        result["excluded"] = "formatting"
    if len(candidates) == 1 and candidates[0]:
        target = candidates[0]
        for text in (new, old):
            paths, _ = section_map(text)
            lines = [line for path, line in zip(paths, text.splitlines()) if path == target]
            if lines:
                result["thread"] = metadata("\n".join(lines[1:]))
                result["fingerprint"] = fingerprint("\n".join(lines))
                result["excerpt"] = "\n".join(lines[1:])[:4000]
                stamps = dates("\n".join(lines[1:]))
                if stamps:
                    result["opening"] = stamps[0].isoformat()
                break
    return result


def resolve(edits, path, budget=200, progress=None, enrich=False, diagnose=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS sections_v3 (rev INTEGER PRIMARY KEY, candidates TEXT NOT NULL)")
        done = 0
        for edit in edits:
            item = dict(edit)
            rev = edit["revid"]
            hint = re.match(r"\s*/\*\s*([^*\s].*?)\s*\*/", edit.get("comment") or "")
            cached = db.execute("SELECT candidates FROM sections_v3 WHERE rev=?", (rev,)).fetchone()
            details = json.loads(cached[0]) if cached else None
            if details and details.get("kind") == "hidden":
                yield dict(item, resolution="summary" if hint else "unavailable", kind="hidden",
                           change=details["change"])
                continue
            if hint and not enrich and not details:
                yield item
                continue
            legacy = details and "change" not in details
            needs_fetch = details is None or (enrich and "analyzed" not in details) or (diagnose and legacy)
            if needs_fetch and done >= budget:
                if hint:
                    yield dict(item, resolution="summary", enrichment="budget")
                    continue
                if details is None:
                    yield dict(item, resolution="budget")
                    continue
                item["enrichment"] = "budget"
            elif needs_fetch:
                done += 1
                if progress and (done == 1 or done % 10 == 0 or done == budget):
                    progress(done, budget)
                try:
                    old, new = revision_pair(rev, edit.get("parentid", 0))
                    details = inspect_pair(old, new)
                    details["analyzed"] = True
                except (KeyError, ValueError, RuntimeError, requests.RequestException):
                    if hint:
                        yield dict(item, resolution="summary", enrichment="unavailable")
                        continue
                    if details is None:
                        yield dict(item, resolution="unavailable")
                        continue
                    item["enrichment"] = "unavailable"
                finally:
                    time.sleep(0.25)
                db.execute("INSERT OR REPLACE INTO sections_v3 VALUES (?,?)", (rev, json.dumps(details)))
                db.commit()
            candidates = details["candidates"]
            details.setdefault("kind", reason(candidates))
            title = details.get("renamed", {}).get("current") or (candidates[0] if len(candidates) == 1 else "")
            if hint and clean(hint[1]) not in (title, title.rsplit(" / ", 1)[-1], details.get("renamed", {}).get("previous")):
                yield dict(item, resolution="summary", candidates=candidates, mismatch=True, change=details.get("change"))
                continue
            yield dict(item, resolved_section=title, **details,
                       resolution="revision-pair" if title else "ambiguous")

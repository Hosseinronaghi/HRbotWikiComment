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


def changed_sections(old, new):
    a, b = old.splitlines(), new.splitlines()
    ah, ac = section_map(old)
    bh, bc = section_map(new)
    found = set()
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            found.update(bh[k:l])
            found.update(ah[i:j])
    if any(max(ac[name], bc[name]) > 1 for name in found):
        found.add("")  # A repeated heading cannot identify a unique thread.
    return sorted(found)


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
    candidates = changed_sections(old, new)
    result = dict(candidates=candidates)
    if old.strip() and not new.strip():
        result["excluded"] = "blanking"
    elif old.split() == new.split():
        result["excluded"] = "formatting"
    if len(candidates) == 1 and candidates[0]:
        target = candidates[0]
        for text in (new, old):
            paths, _ = section_map(text)
            lines = [line for path, line in zip(paths, text.splitlines()) if path == target]
            if lines:
                result["fingerprint"] = fingerprint("\n".join(lines))
                result["excerpt"] = "\n".join(lines[1:])[:4000]
                stamps = dates("\n".join(lines[1:]))
                if stamps:
                    result["opening"] = stamps[0].isoformat()
                break
    return result


def resolve(edits, path, budget=200, progress=None, enrich=False):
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
            if hint and not enrich and not details:
                yield item
                continue
            needs_fetch = details is None or (enrich and "analyzed" not in details)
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
            title = candidates[0] if len(candidates) == 1 else ""
            if hint and clean(hint[1]) != title:
                yield dict(item, resolution="summary", candidates=candidates, mismatch=True)
                continue
            yield dict(item, resolved_section=title, **details,
                       resolution="revision-pair" if title else "ambiguous")

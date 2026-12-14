"""Finite, resumable processing of public revision pairs, including exclusions."""
import json
import sqlite3
import time
from contextlib import closing
import requests
from bot import query
from revision_sections import inspect_pair, revision_pair
from storage import DATABASE


def cached(path=DATABASE):
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='sections_v3'").fetchone():
            return {}
        return {rev: json.loads(data)["change"] for rev, data in
                db.execute("SELECT rev,candidates FROM sections_v3") if '"change"' in data}


def fetch(batch):
    ids = {e[k] for e in batch for k in ("revid","parentid") if e.get(k)}
    result = query(revids="|".join(map(str, sorted(ids))), prop="revisions", rvprop="ids|content", rvslots="main")
    texts = {r["revid"]: r.get("slots", {}).get("main", {}).get("content")
             for page in result["query"]["pages"] for r in page.get("revisions", [])}
    for page in result["query"]["pages"]:
        for revision in page.get("revisions", []):
            if revision.get("slots", {}).get("main", {}).get("texthidden"):
                texts[revision["revid"]] = False
    texts[0] = ""
    return texts


def process(edits, path=DATABASE, size=12, pause=0.5):
    if not 1 <= size <= 20:
        raise ValueError("Invalid batch size")
    known = cached(path)
    pending = [e for e in edits if e["revid"] not in known or known[e["revid"]].get("hidden")]
    failed = []
    errors = (requests.RequestException, RuntimeError, KeyError, ValueError)
    with closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS sections_v3(rev INTEGER PRIMARY KEY, candidates TEXT NOT NULL)")
        for offset in range(0, len(pending), size):
            batch = pending[offset:offset+size]
            try:
                texts = fetch(batch)
            except errors:
                time.sleep(2*pause)
                try:
                    texts = fetch(batch)
                except errors:
                    failed.extend(e["revid"] for e in batch)
                    continue
            for edit in batch:
                rev, parent = edit["revid"], edit.get("parentid", 0)
                old, new = texts.get(parent), texts.get(rev)
                if old is False or new is False:
                    record = dict(candidates=[], kind="hidden", change={"hidden":True}, analyzed=True,
                                  diagnosed=True, checked=time.time())
                    db.execute("REPLACE INTO sections_v3 VALUES (?,?)", (rev, json.dumps(record)))
                    continue
                if old is None or new is None:
                    time.sleep(pause)
                    try:
                        old, new = revision_pair(rev, parent)
                    except errors:
                        failed.append(rev)
                        continue
                details = inspect_pair(old, new)
                details["analyzed"] = True
                db.execute("REPLACE INTO sections_v3 VALUES (?,?)", (rev, json.dumps(details, ensure_ascii=False)))
            db.commit()
            print(f"بررسی نسخه‌ها {offset+len(batch)} / {len(pending)}", flush=True)
            time.sleep(pause)
    return failed

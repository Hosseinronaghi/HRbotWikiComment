"""Public read-only snapshots and resumable contribution history."""
import hashlib
from contextlib import closing
import json
import re
import sqlite3
from pathlib import Path
from detection import clean

DATABASE = Path("output/task6-cache.sqlite")  # Keep the existing database in place.


def connect(path=DATABASE):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS pages (
            title TEXT PRIMARY KEY, rev INTEGER, data TEXT);
        CREATE TABLE IF NOT EXISTS edits (
            rev INTEGER PRIMARY KEY, stamp TEXT, data TEXT);
        CREATE TABLE IF NOT EXISTS sync (
            scope TEXT PRIMARY KEY, head INTEGER);
    """)
    return db


def snapshot(title, revision, loader, path=DATABASE):
    with closing(connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS lead_checked(title TEXT PRIMARY KEY, rev INTEGER)")
        row = db.execute("SELECT data FROM pages JOIN lead_checked USING(title,rev) WHERE title=? AND rev=?", (title, revision)).fetchone()
        if row:
            return json.loads(row[0])
        actual, rows = loader(title)
        db.execute("REPLACE INTO pages VALUES (?,?,?)", (title, actual, json.dumps(rows, ensure_ascii=False)))
        db.execute("REPLACE INTO lead_checked VALUES (?,?)", (title, actual))
        return rows


def history(fetch, limit, refresh=False, path=DATABASE):
    # Only an unbounded completed scan establishes a safe incremental checkpoint.
    with closing(connect(path)) as db, db:
        marker = db.execute("SELECT head FROM sync WHERE scope='all'").fetchone()
        stop = marker[0] if marker and not refresh else None
        if refresh and not limit:
            db.execute("DELETE FROM edits")
            db.execute("DELETE FROM sync")
        head = None
        for edit in fetch(limit):
            if head is None:
                head = edit["revid"]
            if edit["revid"] == stop:
                break
            db.execute("REPLACE INTO edits VALUES (?,?,?)",
                       (edit["revid"], edit["timestamp"], json.dumps(edit, ensure_ascii=False)))
        if not limit and head is not None:
            db.execute("REPLACE INTO sync VALUES ('all',?)", (head,))
        return [json.loads(row[0]) for row in db.execute(
            "SELECT data FROM edits ORDER BY stamp DESC,rev DESC LIMIT ?", (limit or -1,))]


def fingerprint(text):
    return hashlib.sha256(text.replace("\r\n", "\n").strip().encode()).hexdigest()


def archive_root(title):
    return re.split(r"/(?:بایگانی|آرشیو|archive)(?=\s|/|\d|$)", clean(title), maxsplit=1, flags=re.I)[0]


def archive_map(path=DATABASE):
    result = {}
    with closing(connect(path)) as db, db:
        for title, rev, data in db.execute("SELECT title,rev,data FROM pages"):
            root = archive_root(title)
            if root == clean(title):
                continue
            for row in json.loads(data):
                key = root, clean(row["title"])
                result.setdefault(key, []).append(dict(title=title, revision=rev,
                                                       fingerprint=fingerprint(row["wikitext"])))
    return result

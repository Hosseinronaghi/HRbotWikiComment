"""Resolve only project shortcuts and template names, never arbitrary user text."""
import re
import time
from contextlib import closing
import requests
from detection import clean, discussion
from storage import connect, DATABASE


def targets(code):
    for link in code.filter_wikilinks():
        name = str(link.title).strip().lstrip(":").split("#")[0].strip()
        if re.match(r"^(وپ|ویکی پدیا|wp|wikipedia):", clean(name), re.I):
            yield name
    for template in code.filter_templates():
        name = str(template.name).strip()
        if ":" not in name:
            yield "الگو:" + name


def verified(names, query, path=DATABASE):
    names = sorted({n for n in names if 0 < len(n.encode()) <= 255 and not re.search(r"[|{}<>\[\]\n]", n)})
    with closing(connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS wiki_targets(name TEXT PRIMARY KEY, target TEXT, checked INTEGER)")
        now = int(time.time())
        cache = dict(db.execute("SELECT name,target FROM wiki_targets WHERE checked>?", (now-604800,)))
        pending = [name for name in names if name not in cache]
        for i in range(0, len(pending), 25):
            batch = pending[i:i+25]
            try:
                result = query(titles="|".join(batch), redirects=1)["query"]
                edges = {r["from"]: r["to"] for k in ("normalized", "redirects") for r in result.get(k, [])}
                pages = {p["title"] for p in result["pages"] if p.get("pageid") and p["ns"] in (4, 10)}
            except (requests.RequestException, RuntimeError, KeyError) as error:
                print("بررسی مقصد پیوندها کامل نشد", type(error).__name__, flush=True)
                break
            for name in batch:
                seen, dest = set(), name
                while dest in edges and dest not in seen:
                    seen.add(dest)
                    dest = edges[dest]
                cache[name] = dest if dest in pages else ""
                db.execute("REPLACE INTO wiki_targets VALUES (?,?,?)", (name, cache[name], now))
            db.commit()
    return {name: cache[name] for name in names if cache.get(name)}


def lookup(rows, query, path=DATABASE):
    names = {name for row in rows for name in targets(discussion(row["wikitext"]))}
    return verified(names, query, path)

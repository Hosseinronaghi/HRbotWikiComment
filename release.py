"""HRBot publication and recovery, separate from read-only collection."""
import difflib
import json
import os
import re
import tempfile
from pathlib import Path

from bot import sections
from publication import (ARCHIVE_HOME, AWARD_PAGE, BOARDS, ENTRY, PROHIBIT, ROOT,
                         SOURCE, TOPICS, archive, awards, digest, eligible, index,
                         inventory, numbered, parts, read, require)

BUILDERS = {"4": awards, "5": archive, "6": index}


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        f.write(value)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def encoded(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2)


def verify_copies(wiki, checks):
    for title, keys in checks.items():
        page = wiki.read(title)
        _, body, _ = parts(5, page["text"])
        copies = ENTRY.findall(body)
        for key, text in keys.items():
            require(copies.count((key, text)) == 1, "Missing verified copy "+key)


def transfer(wiki, out, selected):
    require(selected and len(set(selected)) == len(selected), "Select unique source fingerprints")
    _, known = inventory(wiki)
    before = wiki.read(SOURCE)
    original = before["text"]
    require(not PROHIBIT.search(original), "Bot exclusion")
    current = list(sections(original))
    checks, remaining = {}, original
    for cat, row in eligible(out, []):
        key = row["fingerprint"]
        if key not in selected:
            continue
        text = row["wikitext"]
        dest = known.get(key, "")
        require(dest.startswith(SOURCE+"/"+cat+"/"), "Copy to expected topic first")
        require(row["source"] == SOURCE and row["revision"] == before["rev"], "Stale or legacy source")
        require(current.count((row["title"], text)) == original.count(text) == 1, "Ambiguous source")
        require(text.startswith("==") and text in remaining, "Missing complete section")
        checks.setdefault(dest, {})[key] = text.strip()
        remaining = remaining.replace(text, "", 1)
        current.remove((row["title"], text))
    require(sum(map(len, checks.values())) == len(selected), "Ineligible selection")
    require(remaining.strip() and list(sections(remaining)) == current, "Unsafe source change")
    verify_copies(wiki, checks)
    return [dict(title=SOURCE, before=before, text=remaining, checks=checks)]


def prepare(wiki, out, task, selected=()):
    skipped = []
    pages = (transfer(wiki, out, selected) if task == "move" else
             BUILDERS[task](wiki, out, skipped))
    changes = [p for p in pages if p["before"]["text"] != p["text"]]
    return dict(version="1.0.0", task=task, skipped=skipped, changes=changes)


def save_plan(root, plan):
    data = encoded(plan)
    key = digest(data)
    folder = root/key
    diff = []
    for p in plan["changes"]:
        title = p["title"]
        diff.extend(difflib.unified_diff(p["before"]["text"].splitlines(),
                                         p["text"].splitlines(), title, title, lineterm=""))
    write(folder/"plan.json", data)
    write(folder/"preview.diff", "\n".join(diff))
    return key

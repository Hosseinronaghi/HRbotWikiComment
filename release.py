"""HRBot publication and recovery, separate from read-only collection."""
import gallery
import difflib
import json
import os
import re
import tempfile
from pathlib import Path

from bot import sections
from publication import AWARDS, KEEP, unsafe, sources, layout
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
        if title == AWARD_PAGE:
            cards = gallery.stored(parts(4, page["text"])[1])
            copies = [(k, v["wikitext"].strip()) for k, v in cards.items()]
        else:
            require(numbered(title, SOURCE, TOPICS), "Invalid archive destination")
            body = layout.records(parts(5, page["text"])[1])
            copies = ENTRY.findall(body)
        for key, text in keys.items():
            require(copies.count((key, text)) == 1, "Missing verified copy "+key)


def movable(out):
    yield from eligible(out, [])
    for row in sources(read(out/"archive-plan.json")):
        if (row["category"] == AWARDS and row["title"] and not row["review"]
                and not KEEP.search(row["wikitext"]) and not unsafe(row["wikitext"])):
            yield AWARDS, row


def transfer(wiki, out, selected, navigation=False):
    require((selected or navigation) and len(set(selected)) == len(selected), "Select unique source fingerprints")
    _, known = inventory(wiki)
    before = wiki.read(SOURCE)
    original = before["text"]
    require(not PROHIBIT.search(original), "Bot exclusion")
    current = list(sections(original))
    checks, remaining = {}, original
    for cat, row in movable(out):
        key = row["fingerprint"]
        if key not in selected:
            continue
        text = row["wikitext"]
        if cat == AWARDS:
            dest = AWARD_PAGE
        else:
            dest = known.get(key, "")
            require(dest.startswith(SOURCE+"/"+cat+"/"), "Copy to expected topic first")
        require(row["source"] == SOURCE and row["revision"] == before["rev"], "Stale or legacy source")
        require(current.count((row["title"], text)) == original.count(text) == 1, "Ambiguous source")
        require(text.startswith("==") and text in remaining, "Missing complete section")
        checks.setdefault(dest, {})[key] = text.strip()
        remaining = remaining.replace(text, "", 1)
        current.remove((row["title"], text))
    require(sum(map(len, checks.values())) == len(selected), "Ineligible selection")
    require(list(sections(remaining)) == current, "Unsafe source change")
    if navigation:
        require(before["rev"] > 0, "Missing source")
        remaining = layout.talk_header(remaining, AWARD_PAGE, ARCHIVE_HOME, ROOT)
    require(remaining.strip(), "Empty source")
    verify_copies(wiki, checks)
    return [dict(title=SOURCE, before=before, text=remaining, checks=checks)]


def prepare(wiki, out, task, selected=()):
    skipped = []
    pages = (transfer(wiki, out, selected, task == "organize") if task in ("move","organize") else
             archive(wiki, out, skipped, selected) if task == "5" and isinstance(selected, set) else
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


def scope(task, title):
    if task in ("move","organize"):
        return title == SOURCE
    if task == "4":
        return title == AWARD_PAGE
    if task == "5":
        return title == ARCHIVE_HOME or numbered(title, SOURCE, TOPICS)
    if task == "6":
        return title == ROOT or numbered(title, ROOT, BOARDS)
    return False


def apply(wiki, root, key, task, limit=1):
    require(re.fullmatch("[a-f0-9]{64}", key) and limit >= 0, "Invalid plan or limit")
    folder = root/key
    plan = read(folder/"plan.json")
    require(digest(encoded(plan)) == key and plan["task"] == task and plan["version"] == "1.0.0", "Plan mismatch")
    journal = folder/"journal.json"
    done = read(journal) if journal.exists() else {}
    count = 0
    for p in plan["changes"]:
        title, before, after = p["title"], p["before"], p["text"]
        require(scope(task, title) and after.strip(), "Outside task scope")
        live = wiki.read(title)
        if live["text"] == after:
            done[title] = live["rev"]
            write(journal, encoded(done))
            continue
        require(title not in done and live == before, "Conflict, prepare again: "+title)
        if limit and count >= limit:
            break
        if task in ("move","organize"):
            if not p.get("checks"):
                require(task == "organize" and p.get("checks") == {} and
                        after == layout.talk_header(live["text"], AWARD_PAGE, ARCHIVE_HOME, ROOT),
                        "Missing copy verification")
            verify_copies(wiki, p["checks"])
        else:
            require(parts(task, after)[::2] == parts(task, live["text"])[::2], "Outside managed region")
        write(folder/"pending.json", encoded(dict(title=title, base=before["rev"])))
        label = {"4":"ثبت نشان‌ها", "5":"بایگانی موضوعی", "6":"مشارکت در گفتگوها",
                 "move":"انتقال گفتگوهای بایگانی‌شده به " + "، ".join("[["+t+"]]" for t in p.get("checks", {}))}
        label["organize"] = ("سامان‌دهی صفحهٔ بحث و انتقال بخش‌های تأییدشده به "
                            f"[[{AWARD_PAGE}]] و [[{ARCHIVE_HOME}]]" if p.get("checks")
                            else "به‌روزرسانی پیوندهای نشان‌ها، نمایهٔ موضوعی و مشارکت در گفتگوها")
        if task in ("move","organize") and hasattr(wiki, "edit_verified"):
            rev = wiki.edit_verified(title, before, after, "ربات: "+label[task],
                                     lambda: verify_copies(wiki, p["checks"]))
        else:
            rev = wiki.edit(title, before, after, "ربات: "+label[task])
        check = wiki.read(title)
        require(check["rev"] == rev and check["text"] == after, "Check saved revision: "+title)
        if task in ("move","organize"):
            verify_copies(wiki, p["checks"])
        done[title] = rev
        write(journal, encoded(done))
        count += 1
    if len(done) == len(plan["changes"]):
        (folder/"pending.json").unlink(missing_ok=True)
    return count, len(plan["changes"])-len(done)

"""Resolve changed sections from public revision pairs, with resumable cache."""
import difflib
import sqlite3
import time
import re
from bot import query
from detection import clean

HEADING = re.compile(r"^(={2,6})\s*(.*?)\s*\1\s*$")
def headings(lines):
    current = ""
    result = []
    for line in lines:
        match = HEADING.match(line)
        if match:
            current = clean(match.group(2))
        result.append(current)
    return result

def changed_sections(old, new):
    a,b = old.splitlines(),new.splitlines()
    ah,bh = headings(a),headings(b)
    found = set()
    for tag,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        found.update(bh[k:l])
        if tag in ("delete","replace"):
            found.update(ah[i:j])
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

def resolve(edits, path, budget=200):
    path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sections (rev INTEGER PRIMARY KEY, title TEXT NOT NULL, state TEXT NOT NULL)")
        done = 0
        for edit in edits:
            item = dict(edit)
            rev = edit["revid"]
            cached = db.execute("SELECT title,state FROM sections WHERE rev=?",(rev,)).fetchone()
            if cached:
                item["resolved_section"],item["resolution"] = cached
            elif done < budget and not edit.get("comment","").lstrip().startswith("/*"):
                done += 1
                try:
                    old,new = revision_pair(rev,edit.get("parentid",0))
                    candidates = changed_sections(old,new)
                    title = candidates[0] if len(candidates)==1 else ""
                    state = "revision-pair" if title else "ambiguous"
                    db.execute("INSERT OR REPLACE INTO sections VALUES (?,?,?)",(rev,title,state))
                    db.commit()
                    item["resolved_section"],item["resolution"] = title,state
                except (KeyError,ValueError,RuntimeError) as exc:
                    item["resolution"] = "unavailable"
                time.sleep(0.25)
            yield item

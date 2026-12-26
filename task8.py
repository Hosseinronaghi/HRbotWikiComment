"""Owner-reviewed spelling edits. One bounded command, at most one article per tick."""
import fcntl
import hashlib
import json
import re
import time
import unicodedata
from datetime import datetime
import mwparserfromhell as mwp
from archive_requests import OWNER, OWNER_ID
from publication import require, read, PROHIBIT
from release import encoded, write

QUEUE = f"کاربر:{OWNER}/صف فرمان ویرایشگر.json"
TTL = 7200
TERMINAL = {"done", "cancelled", "expired", "failed", "disabled", "uncertain"}
WORD = re.compile(r"[\u0600-\u06ff\u200c]{1,100}")
EXCLUDE = re.compile(r"^(?:nobots|bots|ربات‌ها|ربات ها|ربات|بدون[ ‌]?ربات|ربات ممنوع|در حال ویرایش)$", re.I)


def valid_word(s):
    return (isinstance(s, str) and WORD.fullmatch(s) and s[0].isalpha()
            and all(c == "\u200c" or unicodedata.category(c)[0] in "LM" for c in s))


def validate(obj):
    require(isinstance(obj, dict) and set(obj) == {"id", "at", "mode", "action", "jobs", "v"}
            and obj["v"] == "fwn-5" and re.fullmatch("[a-f0-9]{32}", obj["id"])
            and obj["action"] in ("start", "pause", "resume", "cancel")
            and obj["mode"] in ("preview", "apply") and type(obj["at"]) is int, "Invalid command")
    jobs = obj["jobs"]
    require(isinstance(jobs, list) and 1 <= len(jobs) <= 50, "Invalid queue")
    seen = set()
    for job in jobs:
        require(set(job) == {"title", "revid", "edits"}, "Unexpected job fields")
        t = job["title"]
        require(isinstance(t, str) and t.strip() == t and 0 < len(t) <= 255 and
                not re.search(r"[\x00-\x1f\x7f\[\]{}<>|#_]", t) and t not in seen
                and type(job["revid"]) is int and job["revid"] > 0, "Bad title or revision")
        seen.add(t)
        require(isinstance(job["edits"], list) and 1 <= len(job["edits"]) <= 20, "Bad edits")
        for e in job["edits"]:
            require(set(e) == {"start", "old", "value", "code"} and type(e["start"]) is int
                    and 0 <= e["start"] <= 2000000 and type(e["code"]) is int and e["code"] in (1, 2)
                    and valid_word(e["old"]) and valid_word(e["value"]) and e["old"] != e["value"], "Bad word")


def poll(wiki):
    data = wiki.call(titles=QUEUE, prop="info|revisions", rvslots="main",
                     rvprop="ids|timestamp|user|userid|content", curtimestamp=1)
    page, = data["query"]["pages"]
    if "missing" in page:
        return None
    require(page["title"] == QUEUE and page["contentmodel"] == "json" and
            not {"redirect", "invalid"} & page.keys(), "Invalid queue page")
    rev = page["revisions"][0]
    require(rev.get("user") == OWNER and rev.get("userid") == OWNER_ID and
            not {"userhidden", "texthidden"} & rev.keys(), "Invalid operator")
    raw = rev["slots"]["main"]["content"]
    require(len(raw.encode()) <= 150000, "Oversized command")
    obj = json.loads(raw)
    validate(obj)
    stamp = int(datetime.fromisoformat(rev["timestamp"].replace("Z", "+00:00")).timestamp())
    require(obj["at"] <= stamp + 120 and (obj["action"] != "start" or abs(stamp-obj["at"]) <= 120),
            "Invalid timestamp")
    return dict(obj, rev=rev["revid"])


def propose(text, edits):
    require(len(text) <= 2000000 and not PROHIBIT.search(text), "Excluded")
    require(text.count("{{") == text.count("}}") and text.count("[[") == text.count("]]")
            and text.count("<!--") == text.count("-->"), "Ambiguous markup")
    doc = mwp.parse(text)
    require(str(doc) == text, "Parsing error")
    for tpl in doc.filter_templates():
        name = str(tpl.name).split(":")[-1].replace("_", " ").strip()
        require(not EXCLUDE.fullmatch(name), "Excluded template")
    # JavaScript offsets count UTF-16 units. Only direct, top-level Text is eligible.
    ranges, pos = [], 0
    for node in doc.nodes:
        end = pos + len(str(node))
        if isinstance(node, mwp.nodes.Text):
            ranges.append((pos, end))
        pos = end
    buf = text.encode("utf-16-le")
    out, limit = text, len(text)
    for e in sorted(edits, key=lambda a: a["start"], reverse=True):
        start = len(buf[:2*e["start"]].decode("utf-16-le"))
        end = start + len(e["old"])
        require(end <= limit and text[start:end] == e["old"] and
                any(a <= start < end <= b for a, b in ranges), "Wrong position")
        for c in (text[start-1:start] if start else "", text[end:end+1]):
            require(not c or (c not in "_‌" and unicodedata.category(c)[0] not in "LMN"), "Not a whole word")
        line = text[text.rfind("\n", 0, start)+1:text.find("\n", end) if "\n" in text[end:] else len(text)]
        require(not line.startswith((" ", "\t", "=", "|", "!")) and
                not re.search(r"(?i)(?:https?:|www\.|@|<!--|<nowiki|<ref|\{\||\|\})", line), "Technical line")
        out = out[:start] + e["value"] + out[end:]
        limit = start
    return out


def article(wiki, job):
    d = wiki.call(titles=job["title"], prop="info|revisions|templates", inprop="protection",
                  rvprop="ids|content|timestamp", rvslots="main", tllimit=500)
    p, = d["query"]["pages"]
    require("continue" not in d and p["title"] == job["title"] and p["ns"] == 0
            and p["contentmodel"] == "wikitext" and p.get("protection") == []
            and not {"missing", "invalid", "redirect"} & p.keys(), "Excluded page")
    require(not any(EXCLUDE.fullmatch(t["title"].split(":")[-1].replace("_", " ").strip())
                    for t in p.get("templates", [])), "Excluded template")
    r = p["revisions"][0]
    require(r["revid"] == job["revid"], "Stale version")
    text = r["slots"]["main"]["content"]
    return dict(rev=r["revid"], text=text, timestamp=r["timestamp"]), propose(text, job["edits"])


def permit(root, state, reserve=False):
    path = root/"task8-approval.json"
    if not path.exists():
        return False
    cfg = read(path)
    quota = root/"task8-quota.json"
    counters = read(quota) if quota.exists() else {}
    key = hashlib.sha256(str(cfg.get("approval")).encode()).hexdigest()
    used = counters.get(key, 0)
    allowed = (cfg.get("enabled") is True and cfg.get("task") == 8 and
            type(cfg.get("limit")) is int and
            used + sum(r["state"] == "pending" for r in state["results"]) <= cfg["limit"] <= 10000 and
            type(cfg.get("expires")) is int and time.time() < cfg["expires"] and
            bool(re.fullmatch(r"https://fa\.wikipedia\.org/(?:wiki/|w/index\.php\?)\S+", str(cfg.get("approval", "")))))


    if reserve and allowed:
        counters[key] = used + 1
        write(quota, encoded(counters))
    return allowed


def public(root):
    path = root/"task8-state.json"
    if not path.exists():
        return None
    s = read(path)
    return {k: s[k] for k in ("id", "rev", "phase", "mode", "results", "at")}


def step(root, wiki):
    path = root/"task8-state.json"
    s = read(path) if path.exists() else {}
    def save(phase):
        s["phase"] = phase
        write(path, encoded(s))
    if s.get("phase") == "writing":
        for row in s["results"]:
            if row["state"] == "pending":
                row.update(state="uncertain")
                break
        save("uncertain")
        return
    q = poll(wiki)
    if not q:
        return
    key = hashlib.sha256(encoded([q["mode"], q["at"], q["jobs"]]).encode()).hexdigest()
    if q["id"] != s.get("id"):
        require(not s or s["phase"] in TERMINAL or time.time()-s["at"] >= TTL, "Busy")
        require(q["rev"] > s.get("rev", 0)
                and q["id"] not in s.get("seen", []), "Old command")
        s = dict(id=q["id"], rev=q["rev"], at=q["at"], key=key, mode=q["mode"],
                 results=[{"state":"pending"} for _ in q["jobs"]], seen=(s.get("seen", [])+[q["id"]])[-256:])
        save("queued")
    elif s["phase"] in TERMINAL:
        return
    require(key == s["key"] and q["rev"] >= s["rev"], "Changed payload")
    s["rev"] = q["rev"]
    if q["action"] == "cancel":
        return save("cancelled")
    if not -120 <= time.time()-q["at"] < TTL:
        return save("expired")
    if q["action"] == "pause" or (root/"STOP-8").exists():
        return save("paused")
    live = q["mode"] == "apply"
    if live and not permit(root, s):
        return save("awaiting")
    idx = next(i for i, r in enumerate(s["results"]) if r["state"] == "pending")
    job = q["jobs"][idx]
    row = s["results"][idx]
    try:
        if live:
            wiki.login()
            require("bot" in wiki.rights, "Missing bot right")
        before, after = article(wiki, job)
        if live:
            def guard():
                require(permit(root, s) and time.time()-q["at"] < TTL, "Approval expired")
                require(article(wiki, job) == (before, after), "Page changed")
                if poll(wiki) != q or (root/"STOP-8").exists():
                    raise InterruptedError
                require(permit(root, s, reserve=True), "Quota expired")
                save("writing")
            rev = wiki.edit_verified(job["title"], before, after,
                    "ربات: اصلاح تایپی و املایی با بازبینی انسانی (FaWikiTools 0.5)", guard)
            require(type(rev) is int and rev > job["revid"], "Unknown result")
            row.update(state="saved", diff=rev)
        else:
            row.update(state="checked")
    except InterruptedError:
        if s["phase"] == "writing":
            return save("uncertain")
        return save("paused")
    except Exception as exc:
        row.update(state="uncertain" if s["phase"] == "writing" else "failed",
                   reason=str(exc) if isinstance(exc, ValueError) and str(exc) in
                   ("Stale version","Excluded page","Excluded template","Technical line","Wrong position","Not a whole word") else "Check log")
        save(row["state"])
        raise
    save("done" if idx+1 == len(q["jobs"]) else "running")


def tick(root, wiki):
    with (root/"lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        step(root, wiki)

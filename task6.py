"""Task 6: read-only index of public discussion contributions."""
import argparse
from datetime import datetime
import json
import re
from collections import defaultdict, Counter
from pathlib import Path
from bot import query
from threads import role, metadata, location_key
from review import classify_rows, review_sheet
from storage import fingerprint
from detection import clean as normalize, dates, discussion
from contextlib import closing
from storage import connect
from revision_sections import resolve
from storage import DATABASE, history, archive_map, archive_root

USER = "Hosseinronaghi"
ROOT = "کاربر:Hosseinronaghi/گفتگوها"
# Odd namespaces are talk namespaces; project namespace 4 hosts noticeboards.
NAMESPACES = "1|3|4|5|7|9|11|13|15|101|119|829"
RULES = [
    ("انتخابات و دسترسی‌ها", r"درخواست (?:مدیریت|دیوان سالاری|دسترسی)|انتخابات|نظرخواهی مدیریت"),
    ("مدیریتی", r"تابلوی اعلانات مدیران|تابلو اعلانات مدیران|(?<!\w)تام(?:/|$)|قطع دسترسی|هیئت نظارت|درخواست بازبینی قطع دسترسی"),
    ("فنی", r"قهوه خانه/فنی|درخواست ربات|سیاست ربات رانی/درخواست مجوز|تابلوی اعلانات فنی|پودمان|ویرایشگر نیمه خودکار|اشتباه یاب"),
    ("نظرخواهی‌ها", r"نظرخواهی|درخواست انتقال|درخواست ادغام"),
    ("سیاست‌ها و رهنمودها", r"سیاست|رهنمود|شیوه نامه|قواعد نام"),
    ("ویکی‌پروژه‌ها", r"ویکی پروژه"),
    ("اجرایی", r"قهوه خانه/اجرایی|درخواست|تابلوی اعلانات|هماهنگی"),
    ("قهوه‌خانه", r"قهوه خانه"),
]

def classify_page(title, ns, section=""):
    if ns == 3:
        return "کاربران"
    if ns == 1:
        return "مقاله‌ها"
    if ns in (11, 829):
        return "فنی"
    s = normalize(title)
    for category, pattern in RULES:
        if re.search(pattern, s, re.I):
            return category
    if ns in (4,5):
        for category, pattern in RULES:
            if re.search(pattern, normalize(section), re.I):
                return category
    return "گوناگون"

def section_hint(comment):
    match = re.match(r"\s*/\*\s*(.*?)\s*\*/", comment or "")
    return match.group(1).strip() if match else ""

def contributions(limit=0):
    continuation = {}
    count = 0
    while True:
        data = query(list="usercontribs", ucuser=USER, ucnamespace=NAMESPACES,
                     ucprop="ids|title|timestamp|comment|flags", uclimit=100,
                     **continuation)
        for edit in data["query"]["usercontribs"]:
            yield edit
            count += 1
            if count % 500 == 0:
                print(f"مشارکت‌های خوانده‌شده در این اجرا: {count}", flush=True)
            if limit and count >= limit:
                return
        continuation = data.get("continue")
        if not continuation:
            return

def screen(edits, excluded):
    edits = list(edits)
    transfers = defaultdict(list)
    for edit in edits:
        match = re.search(r"^بایگانی (?:نیمه )?خودکار در \[\[([^|\]]+)", normalize(edit.get("comment") or ""))
        if match:
            # A renamed board may retain its historical name in the edit summary.
            target = match[1]
            root = archive_root(target)
            if root != target:
                target = normalize(edit["title"]) + target[len(root):]
            transfers[target].append(edit)
    for edit in edits:
        summary = normalize(edit.get("comment") or "")
        pending = transfers.get(normalize(edit["title"]))
        if pending and not summary and archive_root(edit["title"]) != normalize(edit["title"]):
            stamp = datetime.fromisoformat(edit["timestamp"].replace("Z", "+00:00"))
            for source in reversed(pending):
                delay = (datetime.fromisoformat(source["timestamp"].replace("Z", "+00:00")) - stamp).total_seconds()
                if 0 <= delay <= 15:
                    pending.remove(source)
                    excluded.append(dict(revid=edit["revid"], title=edit["title"], reason="probable-archive-copy",
                                         source=source["title"], source_revision=source["revid"]))
                    break
            else:
                yield edit
            continue
        if re.search(r"\.(?:js|css|json)$", edit["title"], re.I):
            reason = "code"
        elif re.match(r"^(?:بایگانی (?:نیمه )?خودکار|مدل محتوای صفحه|ایجاد صفحه خالی)", summary):
            reason = "maintenance"
        elif re.match(r"^(?:بستن نظرخواهی|بایگانی نظرخواهی|حذف .* از \[\[وپ:نبح|افزودن .*نظرخواهی برای حذف.*توینکل)", summary):
            reason = "board-maintenance"
        elif re.match(r"^(?:آگاه سازی:|اطلاع رسانی: پیشنهاد حذف|خوش آمدگویی به کاربر|(?:الگوی|افزودن).*ابزار تذکر به کاربران)", summary):
            reason = "notification"
        elif re.match(r"^(?:ابرابزار$|جایگزینی با .*اشتباه یاب|ویرایش .* به آخرین تغییری که)", summary):
            reason = "cleanup"
        elif re.match(r"^افزودن \[\[:ویکی پدیا:نظرخواهی برای حذف/[^]]+\]\]\.?$", summary):
            reason = "board-maintenance"
        elif re.match(r"^افزودن .*ابزار اعلان به کاربران", summary):
            reason = "notification"
        elif re.match(r"^افزودن (?:\{\{ادغام شد (?:از|در)\||\[\[الگو:پیشینه حذف\]\])", summary):
            reason = "history-template"
        elif re.match(r"^Hosseinronaghi صفحه", summary) and re.search("منتقل|تغییر ?نام داد", summary):
            reason = "move"
        else:
            yield edit
            continue
        destination = re.search(r"^بایگانی .*?در \[\[([^|\]]+)", summary)
        excluded.append(dict(revid=edit["revid"], title=edit["title"], reason=reason,
                             archive_target=destination[1] if destination else None))


def annotated(edits, excluded, archives):
    for edit in edits:
        if edit.get("batch_requests") and re.search(r"درخواست (?:تغییر ?نام|انتقال)", normalize(edit["title"])):
            excluded.append(dict(revid=edit["revid"], title=edit["title"], reason="request-list",
                                 requests=edit["batch_requests"]))
            continue
        if edit.get("excluded"):
            excluded.append(dict(revid=edit["revid"], title=edit["title"], reason=edit["excluded"]))
            continue
        section = edit.get("resolved_section") or section_hint(edit.get("comment"))
        root = archive_root(edit["title"])
        matches = archives.get((root, normalize(section)), [])
        exact = [m for m in matches if m["fingerprint"] == edit.get("fingerprint")]
        if normalize(edit["title"]) != root:
            edit = dict(edit, archive=edit["title"], archive_method="archive-page")
        elif exact or matches:
            edit = dict(edit, archive_candidates=exact or matches)
            if len(exact) == 1:
                edit.update(archive=exact[0]["title"], archive_method="exact")
        yield edit


def build_index(edits):
    groups = {}
    seen = set()
    edits = list(edits)
    openings = defaultdict(set)
    for edit in edits:
        if edit.get("opening"):
            openings[edit.get("pageid") or edit["title"], normalize(edit["resolved_section"])].add(edit["opening"])
    for edit in edits:
        rev = edit["revid"]
        if rev in seen:
            continue
        seen.add(rev)
        title = edit["title"]
        section = edit.get("resolved_section") or section_hint(edit.get("comment"))
        category = classify_page(title, edit["ns"], section)
        # Without a section hint, avoid merging unrelated edits on the same page.
        archive = edit.get("archive")
        page = archive_root(title) if archive and edit.get("opening") else edit.get("pageid") or title
        known = openings[edit.get("pageid") or title, normalize(section)]
        opening = edit.get("opening") or (next(iter(known)) if len(known) == 1 else None)
        key = (page, normalize(section) if section else rev, opening)
        if key not in groups:
            groups[key] = dict(title=title, section=section, category=category,
                               first=edit["timestamp"], last=edit["timestamp"],
                               revisions=[], titles=[], details=[], review=not section or category == "گوناگون", resolution=edit.get("resolution", "summary" if section else "unknown"))
        row = groups[key]
        if edit.get("mismatch"):
            row["review"] = True
        if edit.get("lead_text") and not section:
            row["_excerpt"] = edit["lead_text"]
            row["untitled"] = True
        if edit.get("thread") and "_thread" not in row:
            row["_thread"] = edit["thread"]
        if edit.get("excerpt") and "_excerpt" not in row:
            row["_excerpt"] = edit["excerpt"]
            row["_fingerprint"] = edit.get("fingerprint")
        row["first"] = min(row["first"], edit["timestamp"])
        row["last"] = max(row["last"], edit["timestamp"])
        row["revisions"].append(rev)
        method = edit.get("resolution", "summary" if section else "unknown")
        row["details"].append(dict(revid=rev, method=method,
                                   participation=role(edit.get("change"), edit), kind=edit.get("kind", method), renamed=edit.get("renamed"),
                                   before=edit.get("before"), after=edit.get("after"),
                                   has_headings=edit.get("has_headings"), enrichment=edit.get("enrichment"), candidates=edit.get("candidates", []),
                                   archive=archive, archive_method=edit.get("archive_method"),
                                   archive_candidates=edit.get("archive_candidates", []),
                                   opening=edit.get("opening")))
        if edit.get("archive_candidates") and not archive:
            row["review"] = True
        if method != row["resolution"]:
            row["resolution"] = "mixed"
        if len(row["revisions"]) > 1 and any(d["method"] == "summary" for d in row["details"]):
            row["review"] = True
        if title not in row["titles"]:
            row["titles"].append(title)
    return consolidate_copies(sorted(groups.values(), key=lambda row: row["last"], reverse=True))


def consolidate_copies(rows):
    # Identical text on unrelated talk pages must not share a review decision.
    by_text = defaultdict(list)
    result = []
    for row in rows:
        digest = row.get("_fingerprint")
        if digest:
            by_text[digest].append(row)
        else:
            result.append(row)
    for digest, items in by_text.items():
        first = items[0]
        if len(items) == 1:
            result.append(first)
            continue
        roots = {archive_root(r["title"]) for r in items}
        pages = {normalize(r["title"]) for r in items}
        openings = [{d["opening"] for d in r["details"] if d.get("opening")} for r in items]
        if (len(roots) == 1 and len(pages) == len(items) and len(openings[0]) == 1
                and all(o == openings[0] for o in openings)
                and any(archive_root(page) != page for page in pages)):
            for copy in items[1:]:
                first["first"] = min(first["first"], copy["first"])
                first["details"].extend(copy["details"])
                first["revisions"].extend(copy["revisions"])
                first["titles"].extend(t for t in copy["titles"] if t not in first["titles"])
            first.update(review=True, archive_copy=True)
            result.append(first)
        else:
            for row in items:
                row["_fingerprint"] = fingerprint(f"{digest}:{min(row['revisions'])}")
                row["review"] = True
                result.append(row)
    return sorted(result, key=lambda row: row["last"], reverse=True)

def local_sections(path):
    # A title alone does not establish that an archived thread is the same one.
    candidates = defaultdict(list)
    with closing(connect(path)) as db:
        for page, data in db.execute("SELECT title,data FROM pages"):
            for record in json.loads(data):
                key = archive_root(page), normalize(record["title"])
                body = record["wikitext"]
                stamps = {d.strftime("%Y-%m-%dT%H:%M") for d in dates(discussion(body).strip_code())}
                candidates[key].append((page, body, stamps))
    return candidates


def topic_index(rows, query_fn=query, path=DATABASE):
    inputs = []
    local = local_sections(path)
    tracking = path.parent/"locations.json"
    locations = json.loads(tracking.read_text(encoding="utf-8")) if tracking.exists() else {}
    for row in rows:
        section = row["section"]
        body = row.pop("_excerpt", "")
        key = row.pop("_fingerprint", None) or fingerprint(
            json.dumps([row["title"], section, min(row["revisions"])], ensure_ascii=False))
        row["topic_source"] = "revision" if body else "heading" if section else "unknown"
        if section and not body:
            matches = [(p, text) for p, text, stamps in local.get((archive_root(row["title"]), normalize(section)), [])
                       if row["first"][:16] in stamps or row["last"][:16] in stamps]
            if len(matches) == 1:
                page, body = matches[0]
                row["topic_source"] = "title-and-minute"
                row["possible_source"] = page
                # A tentative match must not change the original thread's label.
        row["thread"] = metadata(body, row["title"])
        saved = row.pop("_thread", None)
        if saved and saved.get("closure") == "closed":
            row["thread"]["closure"] = "closed"
        signed_key = location_key(body, row["thread"])
        if signed_key and row["topic_source"] == "revision":
            matches = [loc for loc in locations.get(signed_key, [])
                       if archive_root(loc["page"]) == archive_root(row["title"])
                       and loc["page"] != row["title"]]
            if matches:
                row["possible_locations"] = matches
                row["review"] = True
        row["thread"]["section_path"] = section.split(" / ") if section else []
        inputs.append(dict(title=section, wikitext=body, fingerprint=key))
    classify_rows(inputs, query_fn, path)
    for row, item in zip(rows, inputs):
        row.update(topic=item["category"], subtopic=item["subtopic"], topic_review=item["review"],
                   topic_evidence=item["evidence"], fingerprint=item["fingerprint"])
        if row["topic_source"] != "revision" and not item["evidence"].get("manual"):
            row["topic_review"] = item["review"] = True
            item["evidence"]["reasons"].append("تطبیق احتمالی عنوان و زمان" if row["topic_source"] == "title-and-minute"
                                               else "پیام آغازین در دسترس نیست")
        row["index_review"] = row["review"]
    return inputs


def safe_label(value):
    # Prevent raw edit-summary markup from being interpreted as wikitext.
    return str(value).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace("[","&#91;").replace("]","&#93;").replace("{","&#123;").replace("}","&#125;").replace("|","&#124;").replace("\n"," ").replace("~","&#126;").replace("'","&#39;")

def export(rows, out, page_limit=100):
    out.mkdir(parents=True, exist_ok=True)
    (out/"index.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
    review = [r for r in rows if r["review"]]
    (out/"review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    categories = defaultdict(list)
    for row in rows:
        categories[row["category"]].append(row)
    generated = set()
    index = ["== نمایهٔ مشارکت در گفتگوها ==", "نمایهٔ آزمایشی؛ عنوان بخش از خلاصهٔ ویرایش یا مقایسهٔ نسخه‌ها استخراج شده و ممکن است نیازمند بررسی باشد."]
    for category, items in sorted(categories.items()):
        index.append(f"=== {category} ===")
        for offset in range(0,len(items),page_limit):
            page = offset//page_limit+1
            destination = f"{ROOT}/{category}/{page}"
            index.append(f"* [[{destination}|صفحهٔ {page}]]")
            lines = [f"== {category} =="]
            for row in items[offset:offset+page_limit]:
                label = safe_label(row["title"] + (" — "+row["section"] if row["section"] else " — بخش نامشخص"))
                rev = row["revisions"][0]
                diffs = "، ".join(f"[[Special:Diff/{r}|{r}]]" for r in row["revisions"])
                topic = safe_label(row.get("topic", "گوناگون"))
                lines.append(f"* [[Special:PermanentLink/{rev}|{label}]] — {topic} — {row['first'][:10]} تا {row['last'][:10]} — {len(row['revisions'])} ویرایش — {diffs}")
            generated.add(f"{category}-{page}.wiki")
            (out/f"{category}-{page}.wiki").write_text("\n".join(lines)+"\n",encoding="utf-8")
    manifest = out/"generated.json"
    if manifest.exists():
        for name in set(json.loads(manifest.read_text(encoding="utf-8"))) - generated:
            if re.fullmatch(r"[^/\\]+-[0-9]+\.wiki", name):
                (out/name).unlink(missing_ok=True)
    manifest.write_text(json.dumps(sorted(generated), ensure_ascii=False), encoding="utf-8")
    (out/"index.wiki").write_text("\n".join(index)+"\n",encoding="utf-8")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=200,help="Maximum edits; 0 means all public matching contributions")
    parser.add_argument("--resolve-budget",type=int,default=200,help="Maximum new revision pairs; cached results reused")
    parser.add_argument("--refresh", action="store_true", help="Rebuild public history with --limit 0")
    parser.add_argument("--enrich", action="store_true", help="Also fetch opening messages for summary-only and older cached edits")
    parser.add_argument("--diagnose", action="store_true", help="Recheck legacy diffs within budget")
    parser.add_argument("--local-history", action="store_true", help="Use stored contributions without refreshing")
    args = parser.parse_args()
    if args.local_history and args.refresh:
        parser.error("Cannot refresh local-only history")
    if args.refresh and args.limit:
        parser.error("--refresh requires --limit 0")
    if args.limit < 0 or args.resolve_budget < 0:
        parser.error("limit must be nonnegative")
    excluded = []
    print("در حال بررسی تاریخچهٔ مشارکت‌ها…", flush=True)
    edits = history((lambda limit: []) if args.local_history else contributions, args.limit, args.refresh)
    if args.local_history and not edits:
        parser.error("No local history")
    print(f"تعداد مشارکت‌ها برای بررسی: {len(edits)}", flush=True)

    def report_progress(number, budget):
        print(f"در حال مقایسهٔ جفت نسخهٔ {number} از سقف {budget} مقایسهٔ جدید", flush=True)

    resolved = resolve(screen(edits, excluded), DATABASE, args.resolve_budget, progress=report_progress, enrich=args.enrich, diagnose=args.diagnose)
    rows = build_index(annotated(resolved, excluded, archive_map()))
    out = Path("output/task6")
    from audit import audit_index, compare_index
    diagnostics = audit_index(edits, rows, excluded, out)
    compare_index(out, rows, excluded, args.limit)
    topics = topic_index(rows)
    (out/"archive-locations.json").write_text(json.dumps([
        dict(page=r["title"], section=r["section"], locations=r["possible_locations"], revisions=r["revisions"])
        for r in rows if r.get("possible_locations")], ensure_ascii=False, indent=2), encoding="utf-8")
    export(rows, out)
    review_sheet(topics, out)
    from dashboard import render
    render(out, rows, index=True)
    (out/"topics.json").write_text(json.dumps(topics, ensure_ascii=False, indent=2), encoding="utf-8")
    (out/"excluded.json").write_text(json.dumps(excluded, ensure_ascii=False, indent=2), encoding="utf-8")
    stats = dict(diagnostics=diagnostics, total=len(edits), excluded=len(excluded), groups=len(rows),
                 review=sum(r["review"] for r in rows), unknown=sum(not r["section"] for r in rows),
                 participation=Counter(d["participation"] for r in rows for d in r["details"]),
                 topic_review=sum(r["topic_review"] for r in rows),
                 enrichment=Counter(d["enrichment"] for r in rows for d in r["details"] if d.get("enrichment")),
                 topic_sources=Counter(r["topic_source"] for r in rows),
                 topics=Counter(r["topic"] for r in rows),
                 reasons=Counter(e["reason"] for e in excluded),
                 methods=Counter(d["method"] for r in rows for d in r["details"]),
                 archives=Counter(d["archive_method"] for r in rows for d in r["details"] if d["archive_method"]))
    (out/"report.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"مقایسه‌های باقی‌مانده به دلیل سقف اجرا: {stats['methods']['budget']}")
    print(f"مقایسه‌های ناموفق در دریافت نسخه: {stats['methods']['unavailable']}")
    print(f"دریافت پیام آغازین باقی‌مانده در حالت تکمیلی: {stats['enrichment']['budget']}")
    print(f"خارج از نمایه: {len(excluded)}")
    print(f"ویرایش‌ها: {sum(len(r['revisions']) for r in rows)}")
    print(f"گروه‌های پیشنهادی: {len(rows)}")
    print(f"گروه‌های بدون عنوان بخش: {sum(not r['section'] for r in rows)}")
    for category,count in Counter(r["category"] for r in rows).most_common():
        print(f"- {category}: {count}")
    print("No wiki edits.")

if __name__ == "__main__":
    main()

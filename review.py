"""Local feedback and sparse TF-IDF suggestions. Never train on predictions."""
import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from detection import CATEGORIES, clean, evidence
from storage import DATABASE, connect, fingerprint
from wiki_targets import lookup


def terms(text):
    words = [w for w in re.findall(r"[^\W\d_]{2,}", clean(text).lower())
             if w not in {"سلام", "درود", "های", "این", "از", "را", "در", "به", "که", "با", "برای", "شما", "است", "می", "بحث"}]
    return Counter(words + [a+" "+b for a,b in zip(words, words[1:])])


def neighbors(documents, labels):
    vectors = {key: terms(text) for key, text in documents.items()}
    df = Counter(word for vector in vectors.values() for word in vector)
    index = defaultdict(list)
    for key, vector in vectors.items():
        for word, count in vector.items():
            vector[word] = (1 + math.log(count)) * (1 + math.log((len(vectors)+1)/(df[word]+1)))
        norm = math.sqrt(sum(x*x for x in vector.values())) or 1
        for word in vector:
            vector[word] /= norm
            index[word].append((key, vector[word]))
    for key, vector in vectors.items():
        scores = Counter()
        for word, value in vector.items():
            for other, weight in index[word]:
                if key != other:
                    scores[other] += value * weight
        if scores:
            best, value = scores.most_common(1)[0]
            if key not in labels:
                labeled = [(weight, other) for other, weight in scores.items() if other in labels and weight >= 0.35]
                if labeled:
                    value, best = max(labeled)
            if key not in labels and value >= (0.35 if best in labels else 0.65):
                yield key, dict(example=best, topic=labels.get(best, ""), cosine=round(value, 4))


def table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS feedback (
        id TEXT PRIMARY KEY, label TEXT NOT NULL, document TEXT NOT NULL)""")


# Only unchanged messages from the reviewed snapshot. Human labels win.
SNAPSHOT_TOPICS = {
    "4761958110e86733ed957c046b5cfcb70aace48f38caef67d9e0801f2fd9c780": "حذف و نظرخواهی",
    "7ef2db6714d1d8f2ff739407a17ca114133f6203c6a27c845ab9be6f7af31a15": "حذف و نظرخواهی",
    "e53b27477581cd94ca21c617d2df8c74a7f20897a1d0238413fd05471e275023": "موارد اجرایی",
    "0609e9528c7ecfd6bf87cfea85aca544a1d04791e3ce4d9c29fae0b6ae1cffc9": "گوناگون",
    "01c639b689f093022dea6075578ce9f213a5e1a7ac8eef0d0f9fcf6f478bc631": "پیام‌های دوستانه",
    "34fc0307870de9219e41d3a3797ee8ce512266b16e6cf6b360c7097e0aeac9c3": "گوناگون"
}


def classify_rows(rows, query, path=DATABASE):
    aliases = lookup(rows, query, path)
    with closing(connect(path)) as db, db:
        table(db)
        examples = list(db.execute("SELECT id,label,document FROM feedback"))
        labels = {key: label for key,label,_ in examples}
        docs = {key: doc for key,_,doc in examples}
        db.execute("CREATE TABLE IF NOT EXISTS topic_cache (key TEXT PRIMARY KEY, result TEXT)")
        version = "0.9.0:" + fingerprint(json.dumps(aliases, sort_keys=True))
        for row in rows:
            key = row["fingerprint"]
            cache_key = version + fingerprint(json.dumps([row["title"], row["wikitext"]], ensure_ascii=False))
            stored = db.execute("SELECT result FROM topic_cache WHERE key=?", (cache_key,)).fetchone()
            if stored:
                category, check, signals = json.loads(stored[0])
            else:
                category, check, signals = evidence(row["title"], row["wikitext"], aliases)
                db.execute("INSERT OR REPLACE INTO topic_cache VALUES (?,?)",
                           (cache_key, json.dumps([category, check, signals], ensure_ascii=False)))
            docs[key] = row["title"] + " " + signals["first"]
            row.update(category=category, review=check, evidence=signals, subtopic=signals["subtopic"],
                       predicted=category, predicted_confidence=signals["confidence"])
            if check and key in SNAPSHOT_TOPICS and key not in labels:
                row.update(category=SNAPSHOT_TOPICS[key], review=False, subtopic="تطبیق متن نمونه")
                signals.update(snapshot_topic=SNAPSHOT_TOPICS[key])
            if key in labels:
                row.update(category=labels[key], review=False, subtopic="بازبینی انسانی")
                signals.update(confidence="manual", manual=labels[key])
    # Neighbor predictions are advisory only, even when similarity is high.
    suggestions = dict(neighbors(docs, labels))
    for row in rows:
        key = row["fingerprint"]
        if key in suggestions and key not in labels:
            row["evidence"]["similar"] = suggestions[key]
    return rows


def review_sheet(rows, out):
    with (out/"review.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "title", "first", "prediction", "confidence", "suggestion", "confirmed", "label", "similar_id", "cosine"])
        for row in sorted(rows, key=lambda r: not r["review"]):
            e = row["evidence"]
            writer.writerow([row["fingerprint"], "'"+clean(row["title"]), "'"+e["first"][:240],
                             row["predicted"], row["predicted_confidence"],
                             e.get("similar", {}).get("topic", ""), e.get("manual", ""), "",
                             e.get("similar", {}).get("example", ""), e.get("similar", {}).get("cosine", "")])
    checked = [r for r in rows if r["evidence"].get("manual") and r["predicted_confidence"] == "high"]
    correct = sum(r["predicted"] == r["evidence"]["manual"] for r in checked)
    metrics = dict(total=len(rows), review=sum(r["review"] for r in rows),
                   high_checked=len(checked), high_correct=correct,
                   high_accuracy=correct/len(checked) if checked else None,
                   reasons=Counter(reason for r in rows if r["review"] for reason in r["evidence"]["reasons"]))
    (out/"quality.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_labels(file, rows, path=DATABASE):
    known = {row["fingerprint"]: row for row in rows}
    updates = {}
    with file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"id", "label"}.issubset(reader.fieldnames or []):
            raise ValueError("Missing id or label column")
        for record in reader:
            label = (record["label"] or "").strip()
            if not label:
                continue
            key = record["id"]
            if key not in known or key in updates or label not in CATEGORIES + ["-"]:
                raise ValueError(f"Invalid correction on line {reader.line_num}")
            updates[key] = label
    return record_updates(updates, known, path)


def record_updates(updates, known, path):
    with closing(connect(path)) as db, db:
        table(db)
        for key, label in updates.items():
            if label == "-":
                db.execute("DELETE FROM feedback WHERE id=?", (key,))
            else:
                row = known[key]
                db.execute("REPLACE INTO feedback VALUES (?,?,?)",
                           (key, label, row["title"]+" "+row["evidence"]["first"]))
    return len(updates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=" | ".join(CATEGORIES))
    parser.add_argument("file", type=Path)
    parser.add_argument("--task6", action="store_true")
    args = parser.parse_args()
    rows = json.loads(Path("output/task6/topics.json" if args.task6 else "output/archive-plan.json").read_text(encoding="utf-8"))
    print("تعداد اصلاحات ثبت‌شده", apply_labels(args.file, rows))

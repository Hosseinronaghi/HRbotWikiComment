import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from detection import evidence, AWARDS
from review import apply_labels, classify_rows, neighbors, review_sheet
from revision_sections import resolve
from storage import snapshot, fingerprint
from task6 import topic_index, build_index
from wiki_targets import verified


class Messages(unittest.TestCase):
    def test_different_requests(self):
        for text, expected in [
            ("اگر فرصت کردی زحمت عکس ایشان را بکش", "تصاویر و پرونده‌ها"),
            ("خرابکاری مجدد در مقاله انجام شده", "موارد اجرایی"),
            ("نوروزتان پیروز", "پیام‌های دوستانه"),
            ("چگونه یک ربات برای ویرایش بسازیم؟", "مشکلات فنی"),
            ("درخواست میانجیگری دارم", "موارد اجرایی"),
            ("آیا امکان تغییر نام مقاله هست؟", "نام‌گذاری و انتقال"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(evidence("سلام", text)[:2], (expected, False))

    def test_gift_not_award(self):
        self.assertEqual(evidence("یک فنجان چای برای شما!", "[[پرونده:Tea.jpg]]")[0], "پیام‌های دوستانه")
        self.assertEqual(evidence("تبریک", "{{نشان افتخار}}")[0], AWARDS)

    def test_ignore_reply_award(self):
        for stamp in ("۱۲:۰۰، ۲ مه ۲۰۲۴ (UTC)", "2 May 2024, 12:00 (UTC)", "\n:"):
            value = evidence("سلام", "درخواست عکس "+stamp+" [[File:Barnstar.jpg]] حذف سریع")
            self.assertEqual(value[0], "تصاویر و پرونده‌ها")
            self.assertNotIn("حذف", value[2]["first"])

    def test_notice(self):
        category, review, signals = evidence("رفع خطای ویرایشی", "ربات:سلام دوست عزیز خطا")
        self.assertTrue(signals["notice"])
        self.assertEqual(category, "اطلاع‌رسانی‌ها")
        self.assertFalse(review)

    def test_resolved_link(self):
        alias = {"وپ:نمونه": "ویکی‌پدیا:قهوه‌خانه/فنی"}
        self.assertEqual(evidence("سلام", "[[وپ:نمونه|اینجا]]", alias)[0], "مشکلات فنی")
        self.assertTrue(evidence("سلام", "[[وپ:نمونه|اینجا]]")[1])

    def test_template_redirect(self):
        alias = {"الگو:نمونه": "الگو:نشان افتخار"}
        self.assertEqual(evidence("سپاس", "{{نمونه}}", alias)[0], AWARDS)

    def test_tied_and_empty(self):
        self.assertTrue(evidence("سلام", "خرابکاری و تغییر نام")[1])
        self.assertTrue(evidence("سلام", "درود")[1])

    def test_neighbors(self):
        docs = {"a": "زحمت عکس برای بازیکن", "b": "زحمت عکس برای بازیکن جدید", "c": "اعتراض به حذف"}
        results = dict(neighbors(docs, {"a":"تصاویر و پرونده‌ها"}))
        self.assertEqual(set(results), {"b"})
        self.assertEqual(results["b"]["example"], "a")


class Feedback(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.db = self.out/"local.sqlite"
        self.csv = self.out/"labels.csv"
        self.rows = [dict(title="سلام", wikitext="سلام", fingerprint=fingerprint("سلام"))]

    def write(self, records):
        with self.csv.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["id", "label"])
            writer.writerows(records)

    def test_manual_override_and_undo(self):
        key = self.rows[0]["fingerprint"]
        for label in ["مقاله‌ها", "-"]:
            classify_rows(self.rows, Mock(), self.db)
            self.write([(key, label)])
            apply_labels(self.csv, self.rows, self.db)
            classify_rows(self.rows, Mock(), self.db)
            self.assertEqual(self.rows[0]["review"], label == "-")
            self.assertEqual(self.rows[0]["predicted"], "گوناگون")

    def test_no_partial_updates(self):
        key = self.rows[0]["fingerprint"]
        self.write([(key,"مقاله‌ها"), ("invalid","مقاله‌ها")])
        with self.assertRaises(ValueError):
            apply_labels(self.csv, self.rows, self.db)
        self.assertTrue(classify_rows(self.rows, Mock(), self.db)[0]["review"])

    def test_no_accuracy_without_labels(self):
        review_sheet(classify_rows(self.rows, Mock(), self.db), self.out)
        self.assertIsNone(json.loads((self.out/"quality.json").read_text(encoding="utf-8"))["high_accuracy"])

    def test_redirect_cache(self):
        query = Mock(return_value={"query": {
            "normalized":[{"from":"a","to":"b"}], "redirects":[{"from":"b","to":"c"}],
            "pages":[{"title":"c","pageid":1,"ns":4},{"title":"d","missing":True}]}})
        for _ in range(2):
            self.assertEqual(verified(["a","d"], query, self.db), {"a":"c"})
        self.assertEqual(query.call_count, 1)

    def test_no_fetch_for_summary_without_budget(self):
        edit = dict(revid=3, comment="/* الف */")
        result = list(resolve([edit], self.db, 0, enrich=True))[0]
        self.assertEqual(result["resolution"], "summary")
        self.assertEqual(result["enrichment"], "budget")

    @patch("revision_sections.time.sleep")
    @patch("revision_sections.revision_pair", return_value=("", "== الف ==\nزحمت عکس برای مقاله"))
    def test_enrichment(self, pair, sleep):
        edit = dict(revid=3, title="بحث:نمونه", comment="/* الف */", ns=1, timestamp="2024-01-01T10:00:00Z")
        for _ in range(2):
            groups = build_index(resolve([edit], self.db, 1, enrich=True))
            topic_index(groups, Mock(), self.db)
            self.assertEqual(groups[0]["topic"], "تصاویر و پرونده‌ها")
        self.assertEqual(pair.call_count, 1)

    def test_archive_match_requires_timestamp(self):
        body = "== الف ==\nزحمت عکس ۱۰:۰۰، ۱ ژانویه ۲۰۲۴ (UTC)"
        snapshot("بحث:نمونه/بایگانی ۱", 1, lambda _: (1, [dict(title="الف", wikitext=body)]), self.db)
        for minute, source in [("00","title-and-minute"), ("01","heading")]:
            row = dict(revid=3, title="بحث:نمونه", comment="/* الف */", ns=1,
                       timestamp=f"2024-01-01T10:{minute}:00Z")
            groups = build_index([row])
            topic_index(groups, Mock(), self.db)
            self.assertEqual(groups[0]["topic_source"], source)
            self.assertTrue(groups[0]["topic_review"])

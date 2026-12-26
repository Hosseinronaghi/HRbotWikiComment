import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit import audit_index, archive_audit, compare_index
from detection import evidence
from revision_sections import inspect_pair, resolve
from task6 import screen, annotated, build_index


class Analysis(unittest.TestCase):
    def test_lead(self):
        r = inspect_pair("x\n== الف ==\ny", "z\n== الف ==\ny")
        self.assertEqual(r["kind"], "outside-heading")
        self.assertTrue(r["has_headings"])

    def test_blank_boundary(self):
        old = "== الف ==\nیک"
        result = inspect_pair(old, old+"\n\n== ب ==\nدو")
        self.assertEqual(result["candidates"], ["ب"])

    def test_rename(self):
        r = inspect_pair("== نام قدیم ==\nپرسش", "== نام تازه ==\nپرسش")
        self.assertEqual(r["renamed"]["current"], "نام تازه")
        self.assertEqual(r["renamed"]["previous"], "نام قدیم")

    def test_different_bodies_not_rename(self):
        self.assertEqual(inspect_pair("== الف ==\nx","== ب ==\ny")["kind"], "multiple")

    def test_duplicate(self):
        old = "== الف ==\nx\n== الف ==\ny"
        self.assertEqual(inspect_pair(old, old+"z")["kind"], "duplicate-heading")

    def test_multiple(self):
        r = inspect_pair("== الف ==\nx\n== ب ==\ny","== الف ==\na\n== ب ==\nb")
        self.assertEqual(r["kind"], "multiple")
        self.assertEqual(len(r["after"]), 2)

    def test_list_only_on_board(self):
        r = inspect_pair("", "* [[مبدأ]]>[[مقصد]]")
        e = dict(r, revid=1, title="بحث:نمونه")
        self.assertEqual(len(list(annotated([e], [], {}))), 1)
        e["title"] = "ویکی‌پدیا:درخواست تغییرنام رده"
        self.assertEqual(list(annotated([e], [], {})), [])

    def test_category_with_message(self):
        self.assertNotIn("excluded", inspect_pair("", "درود\n[[رده:مقاله]]"))
        self.assertEqual(inspect_pair("", "[[رده:مقاله]]")["excluded"], "category-only")

    def test_summary(self):
        x = dict(revid=1,title="بحث:الف",comment="Hosseinronaghi صفحهٔ [[الف]] را به [[ب]] تغییرنام داد")
        removed = []
        self.assertFalse(list(screen([x], removed)))
        self.assertEqual(removed[0]["reason"], "move")

    def test_content(self):
        for body, expected in [("رده صفحه‌های دارای خطا در ارجاع", "مشکلات فنی"),
                               ("پیش‌نویس مقاله را برای بازبینی فرستادم", "مقاله‌ها"),
                               ("چرا ویرایش من را خنثی کردید؟", "موارد اجرایی")]:
            self.assertEqual(evidence("سلام", body)[:2], (expected, False))

    def test_closure(self):
        r = evidence("نمونه", "{{بسته}} {{شد}} 12:00, 2 May 2024 (UTC)\nخطا در ارجاع")
        self.assertEqual(r[0], "مشکلات فنی")


class Reports(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def test_balance(self):
        with self.assertRaises(ValueError):
            audit_index([dict(revid=1)], [], [], self.out)

    def test_previous(self):
        (self.out/"baseline-index.json").write_text('{"unknown":[1,2,3]}')
        compare_index(self.out, [dict(section="x", revisions=[1])], [dict(revid=2)], 0)
        counts = json.loads((self.out/"comparison.json").read_text())["unknown"]
        self.assertEqual(counts, {"resolved":1,"excluded":1,"not-in-run":1})

    def test_same_signed_body(self):
        rows = [dict(title=x, wikitext=f"== {x} ==\n"+"درود "*15+"12:00, 2 May 2024 (UTC)",
                     origins=[dict(source=x)], fingerprint=x, category="گوناگون", subtopic="")
                for x in ("الف","ب")]
        self.assertEqual(archive_audit(rows,self.out), 1)
        rows[0]["wikitext"] += "تفاوت"
        self.assertEqual(archive_audit(rows,self.out), 0)

    @patch("revision_sections.time.sleep")
    @patch("revision_sections.revision_pair", return_value=("== A ==\nx","== B ==\nx"))
    def test_old_cache(self, pair, sleep):
        db = self.out/"db"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE sections_v3 (rev INTEGER PRIMARY KEY, candidates TEXT)")
            con.execute("INSERT INTO sections_v3 VALUES (1,?)", (json.dumps({"candidates":["A","B"]}),))
        con.close()
        edit = dict(revid=1,title="بحث:صفحه",ns=1,timestamp="2025-01-01T10:00:00Z")
        for _ in range(2):
            rows = build_index(resolve([edit], db, 1, diagnose=True))
            self.assertEqual(rows[0]["section"], "B")
        self.assertEqual(pair.call_count, 1)

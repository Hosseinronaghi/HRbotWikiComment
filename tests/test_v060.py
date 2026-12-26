import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

import requests
from archive_plan import plan
from detection import evidence, AWARDS
from revision_sections import changed_sections, resolve, inspect_pair
from storage import history, snapshot, archive_map, fingerprint
from task6 import screen, annotated, build_index, export


def edit(n, **kwargs):
    return dict(dict(revid=n, title="بحث:الف", ns=1, pageid=8, comment="",
                     timestamp=f"2026-01-01T00:00:{n:02d}Z"), **kwargs)


class Detection(unittest.TestCase):
    def test_signature_and_quotes(self):
        for body in ["[[کاربر:ربات|خطا]]", "<blockquote>[[File:Barnstar.png]]</blockquote>",
                     "{{نقل قول|{{نشان افتخار}}}}", "<nowiki>خطا</nowiki>", "ارتباط کتاب"]:
            self.assertEqual(evidence("سلام", body)[0], "گوناگون")

    def test_heading_counted_once(self):
        self.assertEqual(evidence("ربات", "== ربات ==\nسلام")[2]["scores"]["مشکلات فنی"], 15)

    def test_award_confidence(self):
        self.assertEqual(evidence("این نشان برای شما!", "")[:2], (AWARDS, True))
        self.assertEqual(evidence("سپاس", "{{نشان افتخار}}")[:2], (AWARDS, False))
        self.assertNotEqual(evidence("این نشان چیست؟", "")[0], AWARDS)

    def test_timestamp(self):
        row = dict(wikitext="<ref>12:34, 2 January 2020 (UTC)</ref>۱۲:۴۰، ۳ ژانویه ۲۰۱۹ (UTC)",
                   category="گوناگون", review=True)
        self.assertTrue(plan([row])[0]["last_activity"].startswith("2019"))

    def test_nested_diff(self):
        before = "== الف ==\n=== پاسخ ===\n1\n== ب ==\n=== پاسخ ===\n2"
        self.assertEqual(changed_sections(before, before+"3"), ["ب / پاسخ"])
        self.assertEqual(changed_sections("", "== جدید ==\nمتن"), ["جدید"])

    def test_duplicate_heading(self):
        text = "== الف ==\n1\n== الف ==\n2"
        self.assertIn("", changed_sections(text, text+"3"))

    def test_maintenance(self):
        self.assertEqual(inspect_pair("a b", "a  b")["excluded"], "formatting")
        excluded = []
        rows = list(screen([edit(1, title="الف.css"), edit(2, comment="آگاه‌سازی: حذف"),
                            edit(3, comment="/* بحث */ درخواست حذف")], excluded))
        self.assertEqual(rows, [edit(3, comment="/* بحث */ درخواست حذف")])

    def test_archive_pair(self):
        target = "بحث:الف/بایگانی ۱"
        removed = []
        rows = list(screen([edit(3, comment="بایگانی نیمه‌خودکار در [["+target+"]]"),
                            edit(2, title=target), edit(1, title=target)], removed))
        self.assertEqual(len(rows), 1)
        self.assertEqual(removed[-1]["source_revision"], 3)

    def test_renamed_board(self):
        removed = []
        rows = list(screen([edit(6, comment="بایگانی نیمه‌خودکار در [[بحث:قدیم/بایگانی ۲]]"),
                            edit(5, title="بحث:الف/بایگانی ۲"), edit(4, title="بحث:ب/بایگانی ۲")], removed))
        self.assertEqual([r["revid"] for r in rows], [4])

    def test_homonyms(self):
        rows = build_index([edit(n, resolved_section="پاسخ", opening=str(n), resolution="revision-pair")
                            for n in (1, 2, 1)])
        self.assertEqual(len(rows), 2)


class Persistence(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.db = self.out/"db.sqlite"

    def test_snapshot_and_archive(self):
        body = "== سلام ==\nمتن"
        loader = Mock(return_value=(4, [dict(title="سلام", wikitext=body)]))
        for rev in [4, 4, 5]:
            snapshot("بحث:الف/بایگانی ۱", rev, loader, self.db)
        self.assertEqual(loader.call_count, 2)
        edits = [edit(1, comment="/* سلام */"), edit(2, resolved_section="سلام", fingerprint=fingerprint(body))]
        first, second = annotated(edits, [], archive_map(self.db))
        self.assertNotIn("archive", first)
        self.assertEqual(second["archive_method"], "exact")

    def test_incremental_after_limited_run(self):
        history(lambda n: [edit(1)], 0, path=self.db)
        history(lambda n: [edit(4)], 1, path=self.db)
        def fetch(limit):
            yield from [edit(i) for i in [4, 3, 2, 1]]
            self.fail("read past checkpoint")
        self.assertEqual(len(history(fetch, 0, path=self.db)), 4)
        self.assertEqual(len(history(lambda n: [edit(4)], 0, True, self.db)), 1)

    def test_transaction_rollback(self):
        history(lambda n: [edit(1)], 0, path=self.db)
        def broken(limit):
            yield edit(2)
            raise RuntimeError
        with self.assertRaises(RuntimeError):
            history(broken, 0, True, self.db)
        self.assertEqual(history(lambda n: [edit(1)], 0, path=self.db), [edit(1)])

    @patch("revision_sections.time.sleep")
    @patch("revision_sections.revision_pair", side_effect=[requests.Timeout(), ("", "== سلام ==\nمتن")])
    def test_retry_and_cache(self, pair, sleep):
        for budget, state in [(0, "budget"), (1, "unavailable"), (1, "revision-pair"), (0, "revision-pair")]:
            self.assertEqual(list(resolve([edit(1)], self.db, budget))[0]["resolution"], state)
        self.assertEqual(pair.call_count, 2)

    @patch("revision_sections.time.sleep")
    @patch("revision_sections.revision_pair", return_value=("", "== سلام ==\nمتن"))
    def test_progress_only_for_new_pairs(self, pair, sleep):
        progress = Mock()
        edits = [edit(1, comment="/* سلام */"), edit(2), edit(3)]
        list(resolve(edits, self.db, 1, progress))
        progress.assert_called_once_with(1, 1)
        list(resolve(edits[:2], self.db, 1, progress))
        self.assertEqual(progress.call_count, 1)

    def test_repagination(self):
        rows = build_index([edit(1), edit(2)])
        export(rows, self.out, 1)
        export(rows[:1], self.out, 1)
        self.assertFalse((self.out/"مقاله‌ها-2.wiki").exists())
        self.assertEqual(len(json.loads((self.out/"review.json").read_text())), 1)

import unittest
from datetime import datetime, timezone
from archive_plan import dates, plan

class ArchiveTests(unittest.TestCase):
    def test_persian_date(self):
        self.assertEqual(dates("۱۲:۳۴، ۲ ژانویه ۲۰۲۵ (UTC)")[0].year, 2025)
    def test_unknown_date(self):
        row = dict(wikitext="بدون تاریخ", category="مشکلات فنی", review=False)
        self.assertEqual(plan([row], datetime.now(timezone.utc))[0]["status"], "candidate")
    def test_protected(self):
        row = dict(wikitext="عدم بایگانی", category="مشکلات فنی", review=False)
        self.assertIn("احتمال منع بایگانی", plan([row], datetime.now(timezone.utc))[0]["reasons"])

    def test_pagination(self):
        row = dict(wikitext="متن", category="مشکلات فنی", review=False)
        items = plan([row, row, row], page_limit=2)
        self.assertTrue(items[0]["destination"].endswith("/1"))
        self.assertTrue(items[2]["destination"].endswith("/2"))

    def test_uncertain_goes_to_misc(self):
        row = dict(wikitext="متن", category="پرسش و پاسخ", review=True)
        self.assertEqual(plan([row])[0]["category"], "گوناگون")

    def test_chronological_order(self):
        row = dict(category="مشکلات فنی", review=False)
        late = dict(row, wikitext="۱۲:۰۰، ۲ ژانویه ۲۰۲۵ (UTC)")
        early = dict(row, wikitext="۱۲:۰۰، ۲ ژانویه ۲۰۲۰ (UTC)")
        undated = dict(row, wikitext="بدون تاریخ")
        items = plan([late, undated, early], page_limit=1)
        self.assertEqual(items[0]["wikitext"], early["wikitext"])
        self.assertEqual(items[-1]["wikitext"], undated["wikitext"])

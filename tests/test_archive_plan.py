import unittest
from datetime import datetime, timezone
from archive_plan import dates, plan

class ArchiveTests(unittest.TestCase):
    def test_persian_date(self):
        self.assertEqual(dates("۱۲:۳۴، ۲ ژانویه ۲۰۲۵ (UTC)")[0].year, 2025)
    def test_unknown_date(self):
        row = dict(wikitext="بدون تاریخ", category="مشکلات فنی", review=False)
        self.assertEqual(plan([row], datetime.now(timezone.utc))[0]["status"], "keep")
    def test_protected(self):
        row = dict(wikitext="عدم بایگانی", category="مشکلات فنی", review=False)
        self.assertIn("احتمال منع بایگانی", plan([row], datetime.now(timezone.utc))[0]["reasons"])

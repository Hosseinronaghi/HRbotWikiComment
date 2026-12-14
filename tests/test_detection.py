import unittest
from detection import dates, evidence
from revision_sections import changed_sections

class DetectionTests(unittest.TestCase):
    def test_date_first(self):
        self.assertEqual(dates("۲ ژانویهٔ ۲۰۲۵، ساعت ۱۲:۳۴ (UTC)".replace("ساعت ",""))[0].year,2025)
    def test_date_with_marks(self):
        self.assertEqual(dates("‏۱۲:۳۴، ۲ ژانویهٔ ۲۰۲۵ (UTC)")[0].minute,34)
    def test_structured_award(self):
        self.assertEqual(evidence("سپاس","[[File:Original Barnstar.png]]")[0],"نشان‌ها و تقدیرها")
    def test_question_not_just_punctuation(self):
        self.assertEqual(evidence("نمونه","متن؟")[0],"گوناگون")
    def test_revision_section(self):
        self.assertEqual(changed_sections("== الف ==\nقدیم\n== ب ==\nمتن","== الف ==\nجدید\n== ب ==\nمتن"),["الف"])
    def test_multiple_sections(self):
        self.assertEqual(changed_sections("== الف ==\nقدیم\n== ب ==\nقدیم","== الف ==\nجدید\n== ب ==\nجدید"),["الف","ب"])

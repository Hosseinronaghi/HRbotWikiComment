import unittest
from bot import classify, sections

class Tests(unittest.TestCase):
    def test_technical(self):
        self.assertEqual(classify("مشکل فنی", "خطا")[0], "مشکلات فنی")
    def test_question(self):
        self.assertEqual(classify("پرسش", "چگونه؟")[0], "پرسش و پاسخ")
    def test_award(self):
        self.assertEqual(classify("این نشان برای شما", "")[0], "نشان‌ها و تقدیرها")
    def test_nested(self):
        rows = list(sections("مقدمه\n== الف ==\nمتن\n=== پاسخ ===\nجواب\n== ب ==\nمتن"))
        self.assertEqual(len(rows), 2)
        self.assertIn("جواب", rows[0][1])

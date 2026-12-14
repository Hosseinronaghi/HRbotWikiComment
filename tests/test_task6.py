import unittest
from task6 import classify_page, section_hint, build_index

class Task6Tests(unittest.TestCase):
    def test_namespace(self):
        self.assertEqual(classify_page("بحث کاربر:نمونه",3),"کاربران")
    def test_board(self):
        self.assertEqual(classify_page("ویکی‌پدیا:تابلوی اعلانات مدیران",4),"مدیریتی")
    def test_hint(self):
        self.assertEqual(section_hint("/* نمونه */ پاسخ"),"نمونه")
    def test_group(self):
        base = dict(title="بحث:نمونه",ns=1,pageid=5,timestamp="2025-01-01T00:00:00Z",comment="/* موضوع */")
        rows = build_index([dict(base,revid=1),dict(base,revid=2)])
        self.assertEqual(len(rows),1)
        self.assertEqual(len(rows[0]["revisions"]),2)
    def test_unknown_sections(self):
        base = dict(title="بحث:نمونه",ns=1,pageid=5,timestamp="2025-01-01T00:00:00Z",comment="")
        self.assertEqual(len(build_index([dict(base,revid=1),dict(base,revid=2)])),2)

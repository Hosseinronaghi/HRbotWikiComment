from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from test_publication import Fake, AWARDS, AWARD_PAGE, row, MESSAGE, wrap
from gallery import render, VERSION
from task4_runner import bodies, cycle


class Gallery(TestCase):
    def test_years(self):
        rows = [row(MESSAGE+" [[User:Ali]] 12:00, 1 May "+year+" (UTC)")
                for year in ("2018","2025")]
        text = render(rows+[row()])
        self.assertLess(text.index('id="hr-year-2025"'),text.index('id="hr-year-2018"'))
        self.assertIn("بدون تاریخ",text)
        self.assertIn("۱</div><div",text)
        self.assertEqual(len(bodies(wrap(4,text))),3)
        for r in rows:
            self.assertIn(r["wikitext"],text)

    def test_changed_card(self):
        text = wrap(4,render([row()]))
        with self.assertRaises(ValueError):
            bodies(text.replace(MESSAGE,"changed"))

    def test_migration(self):
        w = Fake()
        w.login = lambda: None
        old = "پیش\n"+wrap(4,MESSAGE+"\n<small>[[Special:PermanentLink/9|منبع]]</small>")+"\nپس"
        w.db[AWARD_PAGE] = dict(rev=2,text=old)
        with TemporaryDirectory() as tmp, patch("task4_runner.collect",return_value=[dict(row(),category=AWARDS)]):
            cycle(w,Path(tmp))
            self.assertFalse(w.calls)
            cycle(w,Path(tmp),True)
            new = w.read(AWARD_PAGE)["text"]
            self.assertIn(VERSION,new)
            self.assertTrue(new.startswith("پیش\n") and new.endswith("\nپس"))
            self.assertEqual(bodies(old), bodies(new))
            cycle(w,Path(tmp),True)
            self.assertEqual(w.calls,[AWARD_PAGE])

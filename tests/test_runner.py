from unittest.mock import patch
from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from task4_runner import cycle
from test_publication import Fake, row, AWARDS, AWARD_PAGE, SOURCE, MESSAGE


class Runner(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.wiki = Fake()
        self.wiki.login = lambda: None
        self.rows = [dict(row(),category=AWARDS)]
        collect = patch("task4_runner.collect",return_value=self.rows)
        self.collect = collect.start()
        self.addCleanup(collect.stop)

    def test_preview(self):
        cycle(self.wiki,self.root)
        self.collect.assert_called_once_with(4)
        self.assertFalse(self.wiki.calls)

    def test_update(self):
        cycle(self.wiki,self.root,True)
        cycle(self.wiki,self.root,True)
        self.rows[0]["revision"] += 1
        self.wiki.db[SOURCE]["rev"] += 1
        cycle(self.wiki,self.root,True)
        self.assertEqual(self.wiki.calls,[AWARD_PAGE])
        self.rows.append(dict(row(MESSAGE+"new"),category=AWARDS,revision=10))
        cycle(self.wiki,self.root,True)
        self.assertEqual(self.wiki.calls,[AWARD_PAGE]*2)
        self.rows.pop()
        with self.assertRaises(ValueError):
            cycle(self.wiki,self.root,True)
        self.assertEqual(len(self.wiki.calls),2)

    def test_changed_source(self):
        self.wiki.db[SOURCE]["rev"] += 1
        with self.assertRaises(ValueError):
            cycle(self.wiki,self.root,True)
        self.assertFalse(self.wiki.calls)

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from manual import Manual, rendered, editor, read


class ManualTests(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.client = Mock(spec=["read","call","pages"])
        self.app = Manual(Path(d.name), self.client)
        self.p = dict(title="کاربر:نمونه/۱", before=dict(rev=1,text="old"),text="</textarea><script>bad()</script>")
        with patch("manual.live_plan",return_value=dict(changes=[self.p],skipped=[])):
            self.app.load("4")

    def test_edit_link(self):
        markup = editor(self.p)
        self.assertIn("action=edit",markup)
        self.assertIn("sandbox=\"allow-scripts\"",markup)
        self.assertNotIn("<script>bad()",markup)

    def test_render(self):
        self.client.call.return_value = dict(parse=dict(headhtml="<html><head></head><body>",text="<img>"))
        markup = rendered(self.client,self.p)
        self.assertEqual(self.client.call.call_args.args,("parse",))
        self.assertIn('sandbox=""',markup)
        self.assertIn("https://fa.wikipedia.org/",markup)

    def test_verified_only(self):
        self.client.read.return_value = self.p["before"]
        self.assertFalse(self.app.check(self.p))
        self.assertFalse(self.app.log.exists())
        self.client.read.return_value = dict(rev=2,text=self.p["text"])
        self.assertTrue(self.app.check(self.p))
        self.assertEqual(read(self.app.log)[self.p["title"]]["revision"],2)

    def test_conflict(self):
        self.client.read.return_value = dict(rev=2,text="changed")
        with self.assertRaises(ValueError):
            self.app.check(self.p)
        self.assertFalse(self.app.log.exists())

    def test_offline(self):
        with patch("manual.prepare",return_value=dict(changes=[self.p],skipped=[])):
            self.app.load("6",True)
        with self.assertRaises(ValueError):
            self.app.check(self.p)
        self.client.read.assert_not_called()

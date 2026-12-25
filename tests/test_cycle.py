from unittest import TestCase
from unittest.mock import patch, Mock
from datetime import date
import toolforge_cycle as tc
from discussion_layouts import archive_page, records, overview, ARCHIVE


class CycleTests(TestCase):
    def test_month_boundary(self):
        for start in (date(2026,12,31), date(2028,2,28), date(2027,2,28)):
            day = start.toordinal()
            self.assertEqual([tc.due(day+i,day,-1) for i in range(5)],
                             [True]*5)
            self.assertFalse(tc.due(day, day, day))

    def test_layout_roundtrip(self):
        body = "== عنوان ==\n[[کاربر:مثال]]\n=== پاسخ ===\nمتن"
        for i in range(3):
            body = records(archive_page("home","root","فنی",1,[1,2],body,2))
        self.assertEqual(body, "== عنوان ==\n[[کاربر:مثال]]\n=== پاسخ ===\nمتن")
        self.assertIn("root/فنی/1",overview(ARCHIVE,{"فنی":{1:3}},"root"))

    def simulate(self, publish, fail=None):
        done = []
        def edit(wiki, root, key, task, limit=1):
            done.append(task)
            if task == fail:
                raise ValueError("interrupted")
            return 1, 0
        plan = dict(changes=[],skipped=[])
        move = dict(changes=[dict(text="after", checks={tc.AWARD_PAGE: {"k":"msg"}})])
        wiki = Mock()
        wiki.read.return_value = dict(text="after", rev=999)
        row = dict(category="test",title="test",fingerprint="k")
        with patch.multiple(tc, requests_for=Mock(return_value={}), read=Mock(return_value={}), snapshot=Mock(return_value={}),
                            verify_copies=Mock(), live_plan=Mock(side_effect=[plan,plan,plan,move]),save_plan=Mock(return_value="test"),
                            select=Mock(return_value=[row]),apply=edit), patch("builtins.print"):
            if fail:
                with self.assertRaisesRegex(ValueError, "interrupted"):
                    tc.cycle(wiki, publish)
            else:
                report = tc.cycle(wiki, publish)
                if publish:
                    self.assertEqual(report["revision"], 999)
                    self.assertEqual(report["awards"], 1)
                    self.assertEqual(report["discussions"], 0)
                    self.assertEqual(report["items"][0]["destination"],tc.AWARD_PAGE)
        return done

    def test_order(self):
        self.assertEqual(self.simulate(False), [])
        self.assertEqual(self.simulate(True), ["4","5","6","organize"])
        for i, task in enumerate("456"):
            self.assertEqual(self.simulate(True, task),list("456"[:i+1]))

    def test_schedule(self):
        from cycle_status import next_slot
        first = 1798229340
        for delta in (-1, 0, 1, 86400, 172799, 172800, 345601):
            nxt = next_slot(first, first+delta)
            self.assertGreater(nxt, first+delta)
            self.assertLessEqual(nxt, first+delta+86400)
            self.assertEqual((nxt-first)%86400, 0)

    def test_required_creation_rights(self):
        new = [dict(title="Example", before=dict(rev=0))]
        for task, right in (("4","createpage"),("5","createtalk"),("6","createpage")):
            with self.assertRaisesRegex(PermissionError, right):
                tc.check_creation({"edit"}, task, new)
            tc.check_creation({right}, task, new)
            tc.check_creation({"edit"}, task, [dict(before=dict(rev=1))])

    def test_retry_keeps_original_slot(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        first = 1798230420
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"first-slot").write_text(str(first))
            for phase in ["FAILED","COMPLETE","RUNNING"]:
                (root/"cycle-status.txt").write_text(f"{first} {phase} RuntimeError")
                if phase == "FAILED":
                    self.assertEqual(tc.retry_slot(root, first+86399, -1), first)
                else:
                    with self.assertRaises(ValueError):
                        tc.retry_slot(root, first+86399, -1)
                for now, last in [(first+86400,-1), (first+1,first//86400)]:
                    with self.assertRaises(ValueError):
                        tc.retry_slot(root, now, last)

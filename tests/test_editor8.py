import json
import time
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import task8 as t
import panel_worker as panel


class Fake:
    def __init__(self):
        self.now = int(time.time())
        self.q = dict(id="a"*32, action="start", at=self.now, v="fwn-5", mode="apply",
                      jobs=[dict(title="آزمون", revid=101, edits=[dict(old="غلط", value="درست", start=3, code=1)])])
        self.rev, self.author, self.base = 105, t.OWNER_ID, 101
        self.writes, self.rights = [], {"bot", "edit"}
        self.before = lambda: None
        self.error = False

    def login(self):
        pass

    def call(self, titles, **kwargs):
        if titles == t.QUEUE:
            p = dict(title=t.QUEUE, contentmodel="json", revisions=[dict(user=t.OWNER, userid=self.author,
                     revid=self.rev, timestamp=datetime.fromtimestamp(self.now, timezone.utc).isoformat(),
                     slots={"main":{"content":json.dumps(self.q)}})])
        else:
            p = dict(title=titles, ns=0, contentmodel="wikitext", protection=[],
                     revisions=[dict(revid=self.base, timestamp="ts", slots={"main":{"content":"😀 غلط و غلط"}})])
        return {"query":{"pages":[p]}}

    def control(self, action):
        self.rev += 1
        self.q["action"] = action

    def edit_verified(self, title, before, after, summary, verify):
        self.before()
        verify()
        self.writes.append((title, before["rev"], after))
        if self.error:
            raise TimeoutError
        return 110


class Editor(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.w = Path(tmp.name), Fake()

    def grant(self, limit=10):
        (self.root/"task8-approval.json").write_text(json.dumps(dict(task=8, enabled=True,
                limit=limit, expires=self.w.now+3600, approval="https://fa.wikipedia.org/wiki/Test")))

    def step(self):
        t.tick(self.root, self.w)
        return t.public(self.root)["phase"]

    def test_no_grant_and_cancel(self):
        self.assertEqual(self.step(), "awaiting")
        self.w.control("cancel")
        self.assertEqual(self.step(), "cancelled")
        self.grant()
        self.assertEqual(self.step(), "cancelled")
        self.assertFalse(self.w.writes)

    def test_owner_and_title(self):
        self.w.author = 4
        with self.assertRaises(ValueError):
            self.step()
        self.w.author = t.OWNER_ID
        self.w.q["jobs"][0]["title"] = "a|b"
        with self.assertRaises(ValueError):
            self.step()

    def test_preview_in_panel(self):
        self.w.q["mode"] = "preview"
        self.assertEqual(self.step(), "done")
        self.assertFalse(self.w.writes)
        with patch.object(panel, "ROOT", self.root):
            v = panel.view()
            self.assertEqual(v["task8"]["results"], [{"state":"checked"}])
            self.assertNotIn("غلط", json.dumps(v, ensure_ascii=False))

    def test_utf16_receipt_and_replay(self):
        self.grant()
        self.assertEqual(self.step(), "done")
        self.w.control("resume")
        self.assertEqual(self.step(), "done")
        self.assertEqual(self.w.writes, [("آزمون", 101, "😀 درست و غلط")])
        self.assertEqual(t.public(self.root)["results"][0]["diff"], 110)

    def test_pause_in_guard_and_resume(self):
        self.grant()
        self.w.before = lambda: self.w.control("pause")
        self.assertEqual(self.step(), "paused")
        self.assertEqual(self.step(), "paused")
        self.w.control("resume")
        self.w.before = lambda: None
        self.assertEqual(self.step(), "done")
        self.assertEqual(len(self.w.writes), 1)

    def test_stale_before_send(self):
        self.grant()
        self.w.before = lambda: setattr(self.w, "base", 102)
        with self.assertRaises(ValueError):
            self.step()
        self.assertEqual(self.step(), "failed")
        self.assertFalse(self.w.writes)

    def test_lost_response_never_retried(self):
        self.grant()
        self.w.error = True
        with self.assertRaises(TimeoutError):
            self.step()
        self.assertEqual(self.step(), "uncertain")
        self.assertEqual(len(self.w.writes), 1)

    def test_quota_across_commands(self):
        self.grant(1)
        self.assertEqual(self.step(), "done")
        self.w.q.update(id="b"*32)
        self.w.rev += 1
        self.assertEqual(self.step(), "awaiting")
        self.assertEqual(len(self.w.writes), 1)

    def test_code_and_exclusions(self):
        for text in ["{{غلط}}", "[[غلط]]", "غلطی", "<ref>غلط</ref>", "غلط {{nobots}}", "غلط {{ربات ممنوع}}", "<!--غلط-->"]:
            with self.assertRaises(ValueError):
                t.propose(text,[dict(start=text.index("غلط"),old="غلط",value="درست",code=1)])

    def test_changed_payload_and_ttl(self):
        self.assertEqual(self.step(), "awaiting")
        self.w.q["mode"] = "preview"
        with self.assertRaises(ValueError):
            self.step()
        self.w.q["mode"] = "apply"
        with patch.object(t.time, "time", return_value=self.w.now+7201):
            self.assertEqual(self.step(), "expired")

    def test_multiple_articles_and_stop(self):
        self.w.q["jobs"].append(dict(self.w.q["jobs"][0],title="مقاله دوم"))
        self.grant()
        self.assertEqual(self.step(), "running")
        (self.root/"STOP-8").touch()
        self.assertEqual(self.step(), "paused")
        self.assertEqual(len(self.w.writes), 1)
        (self.root/"STOP-8").unlink()
        self.assertEqual(self.step(), "done")
        self.assertEqual(len(self.w.writes), 2)

    def test_cancel_before_first_poll(self):
        self.grant()
        self.w.control("cancel")
        self.assertEqual(self.step(), "cancelled")
        self.assertFalse(self.w.writes)

    def test_restart_after_uncertain_write(self):
        self.step()
        path = self.root/"task8-state.json"
        state = json.loads(path.read_text())
        state["phase"] = "writing"
        path.write_text(json.dumps(state))
        self.grant()
        self.assertEqual(self.step(), "uncertain")
        self.assertEqual(t.public(self.root)["results"][0]["state"], "uncertain")
        self.assertFalse(self.w.writes)

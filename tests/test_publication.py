import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from publication import (AWARD_PAGE, AWARDS, SOURCE, ROOT, archive, index, inventory,
                         fingerprint, parts, unsafe, wrap, awards, paginate)
from release import prepare, apply, save_plan
from wiki_client import Wiki

MESSAGE = "== عنوان ==\nمتن\n=== پاسخ ===\nپاسخ\n"
INTRO = "توضیحات\n"
OTHER = "== دیگر ==\nمتن دیگر"


class Fake:
    def __init__(self):
        self.db = {SOURCE: dict(rev=9, text=INTRO+MESSAGE+OTHER)}
        self.calls = []

    def read(self, title):
        return self.db.get(title, dict(rev=0, text=""))

    def pages(self, ns, prefix):
        return [t for t in self.db if t.split(":",1)[1].startswith(prefix)]

    def edit(self, title, before, text, summary):
        assert self.read(title) == before
        self.calls.append(title)
        self.db[title] = dict(rev=before["rev"]+1, text=text)
        return before["rev"]+1


def row(body=MESSAGE):
    return dict(title="عنوان", wikitext=body, source=SOURCE, revision=9, review=False,
                fingerprint=fingerprint(body), category="گوناگون", status="candidate")


class Publication(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = Path(d.name)
        self.w = Fake()
        self.put("archive-plan", [row()])
        self.put("awards", [dict(row(),category=AWARDS)])

    def put(self, name, obj):
        p = self.out/(name+".json")
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text(json.dumps(obj),encoding="utf-8")

    def plan(self, task="5"):
        return save_plan(self.out, prepare(self.w, self.out, task,
                                           [fingerprint(MESSAGE)] if task=="move" else []))

    def copy(self):
        apply(self.w,self.out,self.plan(),"5",0)

    def test_marker_guard(self):
        for text in ("manual",wrap(4,"")+wrap(4,""),"{{nobots}}"+wrap(4,"")):
            with self.assertRaises(ValueError):
                parts(4,text)

    def test_patterns(self):
        self.assertTrue(unsafe("~~~"))
        self.assertTrue(unsafe("{{subst:X}}"))
        self.assertFalse(unsafe("<nowiki>~~~~</nowiki>"))
        self.assertTrue(unsafe("<nowiki/>~~~~"))

    def test_awards(self):
        self.w.db[AWARD_PAGE] = dict(rev=1,text="A"+wrap(4,"old")+"B")
        apply(self.w,self.out,self.plan("4"),"4")
        self.assertEqual(parts(4,self.w.read(AWARD_PAGE)["text"])[::2], ("A","B"))
        self.assertFalse(prepare(self.w,self.out,"4")["changes"])

    def test_bytes(self):
        self.assertEqual(len(list(paginate(["ی"*26000]*2,100,"",6))),2)

    def test_count(self):
        self.put("archive-plan",[row(MESSAGE+str(i)) for i in range(31)])
        self.copy()
        pages, known = inventory(self.w)
        self.assertEqual(len(known),31)
        self.assertEqual(len(pages["گوناگون"]),2)
        self.assertFalse(prepare(self.w,self.out,"5")["changes"])

    def test_conflict(self):
        key = self.plan()
        title = archive(self.w,self.out,[])[0]["title"]
        self.w.db[title] = dict(rev=8,text="human edit")
        with self.assertRaises(ValueError):
            apply(self.w,self.out,key,"5")
        self.assertFalse(self.w.calls)

    def test_lost_response(self):
        key = self.plan()
        original = self.w.edit
        def fail(*args):
            original(*args)
            raise TimeoutError
        with patch.object(self.w,"edit",fail), self.assertRaises(TimeoutError):
            apply(self.w,self.out,key,"5")
        self.assertEqual(apply(self.w,self.out,key,"5"), (1,0))
        self.assertEqual(len(self.w.calls),2)

    def test_snapshot(self):
        key = self.plan()
        with self.assertRaises(ValueError):
            apply(self.w,self.out,key,"4")
        self.put(key+"/plan",{})
        with self.assertRaises(ValueError):
            apply(self.w,self.out,key,"5")

    def test_copy_before_move(self):
        with self.assertRaises(ValueError):
            self.plan("move")
        self.copy()
        self.assertEqual(self.w.read(SOURCE)["text"],INTRO+MESSAGE+OTHER)
        key = self.plan("move")
        apply(self.w,self.out,key,"move")
        self.assertEqual(self.w.read(SOURCE)["text"],INTRO+OTHER)

    def test_changed_copy(self):
        self.copy()
        key = self.plan("move")
        self.w.db[self.w.calls[0]]["text"] = wrap(5,"changed")
        with self.assertRaises(ValueError):
            apply(self.w,self.out,key,"move")
        self.assertNotIn(SOURCE,self.w.calls)

    def test_new_reply(self):
        self.copy()
        key = self.plan("move")
        self.w.db[SOURCE]["text"] += "new"
        with self.assertRaises(ValueError):
            apply(self.w,self.out,key,"move")

    def test_invalid_item(self):
        self.put("archive-plan",[row(),row()])
        with self.assertRaises(ValueError):
            self.plan()

    def test_index(self):
        group = dict(category="فنی", title="{{X}}", section="", topic="فنی", revisions=[1],
                     first="2026-01-01", last="2026-01-02", review=True, topic_review=True)
        self.put("task6/index",[group])
        self.put("task6/report",dict(total=2,groups=1,excluded=1,methods={}))
        self.put("task6/failed",[])
        self.put("task6/excluded",[dict(revid=2)])
        self.put("task6/old",[])
        pages = index(self.w,self.out,[])
        self.assertEqual(pages[-1]["title"],ROOT)
        self.assertNotIn("{{X}}",pages[0]["text"])
        self.put("task6/excluded",[dict(revid=1)])
        with self.assertRaises(ValueError):
            index(self.w,self.out,[])

    @patch("wiki_client.time.sleep")
    def test_api_guard(self, sleep):
        w = Wiki()
        w.token = "test"
        with patch.object(w,"call",return_value={"edit":{"result":"Success","newrevid":8}}) as call:
            w.edit("test",dict(rev=7),"new","summary")
            self.assertEqual(call.call_args.kwargs["baserevid"],7)
            w.edit("test",dict(rev=0),"new","summary")
            self.assertTrue(call.call_args.kwargs["createonly"])

    @patch.dict("os.environ",HRBOT_LOGIN="HRBot@test",HRBOT_PASSWORD="test")
    def test_wrong_user(self):
        w = Wiki()
        with patch.object(w,"call",side_effect=[{"query":{"tokens":{"logintoken":"x"}}},
            {"login":{"result":"Success"}},{"query":{"userinfo":{"name":"other"}}}]):
            with self.assertRaises(RuntimeError):
                w.login()
        self.assertIsNone(w.token)

    def test_partial_refresh(self):
        from publish import snapshot, live_plan
        for path in ("task6/index","task6/report","task6/excluded","task6/failed"):
            self.put(path,[])
        self.put("complete",snapshot(self.out))
        self.assertTrue(live_plan(self.w,self.out,"5",[])["changes"])
        self.put("task6/index",[{}])
        with self.assertRaises(ValueError):
            live_plan(self.w,self.out,"5",[])

    def test_stale_source(self):
        from publish import snapshot, live_plan
        for path in ("task6/index","task6/report","task6/excluded","task6/failed"):
            self.put(path,[])
        self.put("complete",snapshot(self.out))
        self.w.db[SOURCE]["rev"] += 1
        with self.assertRaises(ValueError):
            live_plan(self.w,self.out,"4",[])

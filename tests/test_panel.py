import fcntl
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, Mock
from tempfile import TemporaryDirectory
import panel_worker as pw
import toolforge_cycle as tc
from bot import collect, SOURCE
from detection import AWARDS, structured_gift
from discussion_layouts import talk_header, ARCHIVE
from publication import AWARD_PAGE, ARCHIVE_HOME, ROOT, parts
from release import prepare, apply, save_plan
from test_publication import Fake, INTRO, OTHER
from archive_plan import plan
from verified_move import select
from gallery import stored


class Panel(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patcher = patch.object(pw, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cmd = dict(id="f"*32, action="4", at=100)
        self.rev = dict(revid=99, user=pw.OWNER, userid=pw.OWNER_ID, timestamp="1970-01-01T00:01:40Z",
                        slots={"main":{"content":json.dumps(self.cmd)}})
        self.page = dict(title=pw.REQUEST, contentmodel="json", revisions=[self.rev])

    def test_owner(self):
        self.assertEqual(pw.command(self.page, 101), dict(self.cmd, rev=99))
        for bad in (dict(user="Other"),dict(userid=1),dict(userhidden=True),dict(texthidden=True)):
            self.assertIsNone(pw.command(dict(self.page,revisions=[dict(self.rev,**bad)]),101))
        for bad in (dict(title="Other"),dict(contentmodel="wikitext"),dict(redirect=True)):
            self.assertIsNone(pw.command(dict(self.page,**bad),101))

    def test_commands(self):
        self.assertIsNone(pw.command(self.page,100+pw.TTL))
        for bad in (dict(action="run"),dict(action=["4"]),dict(id="bad"),dict(at=500),dict(extra="shell")):
            self.rev["slots"]["main"]["content"]=json.dumps(dict(self.cmd, **bad))
            self.assertIsNone(pw.command(self.page,101))

    @patch("panel_worker.announce")
    @patch("panel_worker.perform",return_value={})
    @patch("panel_worker.poll")
    def test_serialized(self,poll,perform,announce):
        poll.return_value=dict(self.cmd,rev=99)
        with (self.root/"lock").open("a") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            pw.tick()
            perform.assert_not_called()
        pw.tick()
        pw.tick()
        poll.return_value=dict(self.cmd,rev=100)
        pw.tick()
        perform.assert_called_once_with("4")
        self.assertEqual(pw.view()["manual"]["phase"],"done")

    @patch("panel_worker.announce")
    @patch("panel_worker.perform")
    @patch("panel_worker.poll")
    def test_changed_request(self,poll,perform,announce):
        poll.side_effect=[dict(self.cmd,rev=99),None]
        pw.tick()
        perform.assert_not_called()

    def test_pause_resume(self):
        pw.perform("pause4")
        pw.perform("pause6")
        pw.perform("resume4")
        self.assertEqual(pw.view()["paused"],["6"])
        self.assertFalse((self.root/"last-cycle-day").exists())

    def test_scoped_publish(self):
        for task in "456":
            w=Mock()
            plan=dict(changes=[],skipped=[])
            with patch.multiple(tc,read=Mock(return_value={}),snapshot=Mock(return_value={}),
                    live_plan=Mock(return_value=plan),save_plan=Mock(return_value="test"),
                    apply=Mock(return_value=(0,0)),requests_for=Mock(return_value={}),
                    select=Mock(return_value=[])), patch("builtins.print"):
                result=tc.cycle(w,True,task)
                self.assertEqual(list(result["tasks"]),[task])
                self.assertEqual([x.args[3] for x in tc.apply.call_args_list],[task])
                if task=="6":
                    tc.select.assert_not_called()
                    tc.requests_for.assert_not_called()
                    self.assertEqual(tc.live_plan.call_count,1)
                else:
                    self.assertEqual(tc.select.call_args.kwargs["awards"],task=="4")
                    self.assertEqual(tc.select.call_args.kwargs["discussions"],task=="5")
                tc.apply.reset_mock()
                self.assertEqual(tc.cycle(w,False,task)["candidates"],0)
                tc.apply.assert_not_called()

    def test_navigation(self):
        args=(AWARD_PAGE,ARCHIVE_HOME,ROOT)
        new=talk_header(OTHER,*args)
        old=new.replace("|"+ARCHIVE+"]]", "|نمایهٔ موضوعی]]")
        self.assertNotEqual(old,new)
        self.assertEqual(talk_header(old,*args),new)
        with self.assertRaises(ValueError):
            talk_header(old.replace("flex","block"),*args)

    def test_gift_with_replies(self):
        title="این فنجان قهوه برای شما!"
        text="== "+title+" ==\n[[پرونده:Cup-o-coffee-simple.svg|100px]] بفرمایید قهوه! [[کاربر:الف]] ۱۳ دسامبر ۲۰۲۶، ساعت ۲۳:۳۵ (UTC)\n:ممنون\n=== پاسخ ===\nمرسی\n"
        self.assertTrue(structured_gift(title,text))
        self.assertFalse(structured_gift("بحث دربارهٔ قهوه",text))
        self.assertFalse(structured_gift(title,"سلام\n: "+text.split("\n",1)[1]))
        self.assertFalse(structured_gift(title,"بفرمایید قهوه!"))
        raw=dict(source=SOURCE,title=title,revision=9,wikitext=text)
        def classify(rows,query):
            return [dict(r,category="پیام‌های دوستانه",review=False) for r in rows]
        with patch("bot.archives",return_value=[]), patch("bot.query",return_value={"query":{"pages":[]}}), \
                patch("bot.snapshot",return_value=[raw]), patch("bot.classify_rows",side_effect=classify):
            rows=collect(5)
        self.assertEqual(rows[0]["category"],AWARDS)
        w=Fake()
        w.db[SOURCE]["text"]=INTRO+text+OTHER
        for name,value in (("archive-plan",plan(rows)),("awards",rows)):
            (self.root/(name+".json")).write_text(json.dumps(value))
        keys=[r["fingerprint"] for r in select(self.root,awards=True)]
        self.assertEqual(len(keys),1)
        with self.assertRaises(ValueError):
            prepare(w,self.root,"organize",keys)
        for task in ("4","organize"):
            key=save_plan(self.root,prepare(w,self.root,task,keys))
            apply(w,self.root,key,task)
        self.assertEqual(stored(parts(4,w.read(AWARD_PAGE)["text"])[1])[keys[0]]["wikitext"],text)
        self.assertTrue(w.read(SOURCE)["text"].endswith(INTRO+OTHER))

    def test_interruption_never_retries(self):
        job=dict(self.cmd,rev=80,phase="running")
        pw.write(self.root/"panel-state.json",pw.encoded(dict(manual=job)))
        with patch("panel_worker.announce"),patch("panel_worker.poll",return_value=dict(self.cmd,rev=80)), \
                patch("panel_worker.perform") as perform:
            pw.tick()
            perform.assert_not_called()
            self.assertEqual(pw.view()["manual"]["phase"],"interrupted")

    def test_publish_minimal_status(self):
        pw.write(self.root/"once-success.json",pw.encoded(dict(tasks={},items=["private"],awards=2)))
        w=Mock()
        w.call.return_value={"query":{"pages":[dict(title=pw.STATUS,contentmodel="wikitext",missing=True)]}}
        with patch("panel_worker.Wiki",return_value=w):
            pw.publish_status()
            pw.publish_status()
            w.edit.assert_called_once()
            title,_,text,_=w.edit.call_args.args
            self.assertEqual(title,pw.STATUS)
            self.assertNotIn("private",text)
            self.assertEqual(json.loads(text[8:-9])["once"]["awards"],2)

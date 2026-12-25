from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock, patch
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from activity import inactive
from discussion_layouts import overview, ARCHIVE, INDEX, talk_header
from test_publication import Fake, row, MESSAGE, INTRO, OTHER
from publication import SOURCE, AWARD_PAGE, ARCHIVE_HOME, ROOT, AWARDS
from release import prepare, save_plan, apply
from verified_move import select
import toolforge_cycle as tc

NOW = datetime(2026,12,26,tzinfo=timezone.utc)


def revision(rid, age, body):
    return dict(revid=rid, parentid=rid-1, timestamp=(NOW-age).isoformat(),
                slots=dict(main=dict(content=body)))


def page(*revs, more=False):
    data = {"query":{"pages":[dict(title=SOURCE, revisions=list(revs))]}}
    if more:
        data["continue"] = dict(rvcontinue="next")
    return data


class Activity(TestCase):
    def setUp(self):
        self.wiki = Mock()
        self.latest = revision(9, timedelta(days=1), MESSAGE+OTHER)
        self.old = revision(7, timedelta(days=30), MESSAGE)
        self.middle = revision(8, timedelta(days=4), MESSAGE)
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def test_threshold_and_pagination(self):
        self.wiki.call.side_effect = [page(self.latest,more=True),page(self.middle,self.old)]
        self.assertEqual(inactive(self.wiki,[row()],NOW), {row()["fingerprint"]})
        self.assertEqual(self.wiki.call.call_args.kwargs["rvcontinue"],"next")
        self.wiki.call.side_effect = [page(revision(9,timedelta(days=30,seconds=-1),MESSAGE))]
        self.assertFalse(inactive(self.wiki,[row()],NOW))

    def test_unsigned_reply_and_revert(self):
        self.middle["slots"]["main"]["content"] += ":پاسخ بدون امضا"
        self.wiki.call.return_value = page(self.latest,self.middle,self.old)
        self.assertFalse(inactive(self.wiki,[row()],NOW))

    def test_missing_and_recent(self):
        self.wiki.call.return_value = page(self.latest,self.old)
        with self.assertRaises(ValueError):
            inactive(self.wiki,[row()],NOW)
        self.middle["texthidden"] = True
        self.wiki.call.return_value = page(self.latest,self.middle,self.old)
        self.assertFalse(inactive(self.wiki,[row()],NOW))
        self.assertFalse(inactive(self.wiki,[dict(row(),last_activity=NOW.isoformat())],NOW))

    def test_both_transfers_and_navigation(self):
        wiki = Fake()
        award = dict(row(), category=AWARDS, status="keep")
        message = dict(row(OTHER),title="دیگر")
        (self.out/"awards.json").write_text(json.dumps([award]))
        (self.out/"archive-plan.json").write_text(json.dumps([award,message]))
        def run(task, keys=()):
            plan = prepare(wiki,self.out,task,keys)
            return apply(wiki,self.out,save_plan(self.out,plan),task,0)
        run("4")
        keys = [award["fingerprint"],message["fingerprint"]]
        with self.assertRaises(ValueError):
            run("organize", keys)
        self.assertEqual(wiki.read(SOURCE)["text"],INTRO+MESSAGE+OTHER)
        run("5")
        wiki.call = Mock(return_value=page(revision(9,timedelta(days=31),INTRO+MESSAGE+OTHER)))
        with patch("activity.datetime") as dt:
            dt.now.return_value = NOW
            dt.fromisoformat = datetime.fromisoformat
            self.assertEqual([r["fingerprint"] for r in select(self.out,True,True,wiki)],keys)
        self.assertEqual(run("organize",keys),(1,0))
        result = wiki.read(SOURCE)["text"]
        self.assertEqual(result,talk_header(INTRO,AWARD_PAGE,ARCHIVE_HOME,ROOT))
        self.assertIn(MESSAGE,wiki.read(AWARD_PAGE)["text"])
        self.assertIn(OTHER,wiki.read(SOURCE+"/گوناگون/1")["text"])
        self.assertEqual(run("organize"),(0,0))

    def test_header_only_and_preservation(self):
        wiki = Fake()
        (self.out/"archive-plan.json").write_text("[]")
        plan = prepare(wiki,self.out,"organize")
        apply(wiki,self.out,save_plan(self.out,plan),"organize")
        text = wiki.read(SOURCE)["text"]
        self.assertTrue(text.endswith(INTRO+MESSAGE+OTHER))
        for target in [AWARD_PAGE,ARCHIVE_HOME,ROOT]:
            self.assertEqual(text.count("[["+target+"|"),1)
        with self.assertRaises(ValueError):
            talk_header(text.replace("نشان‌های دوستان","دستی"),AWARD_PAGE,ARCHIVE_HOME,ROOT)

    def test_number_only(self):
        for theme in (ARCHIVE,INDEX):
            result = overview(theme,{"فنی":{1:5,2:2}},"home")
            self.assertIn("mw-collapsible mw-collapsed",result)
            self.assertIn("[[home/فنی/2|۲]]",result)
            self.assertNotIn("صفحهٔ ۱",result)

    def test_once_preserves_schedule(self):
        state = self.out/"last-cycle-day"
        state.write_text("20812")
        report = dict(awards=1, discussions=3)
        with patch.object(tc,"ROOT",self.out), patch.object(tc,"Wiki"), patch.object(tc.os,"chdir"), \
                patch.object(tc.subprocess,"run"), patch.object(tc,"cycle",return_value=report), \
                patch("sys.argv",["cycle","--once","--publish-and-move"]), patch("builtins.print"):
            tc.main()
        self.assertEqual(state.read_text(),"20812")
        self.assertFalse((self.out/"cycle-status.txt").exists())
        self.assertTrue((self.out/"once-success.json").exists())

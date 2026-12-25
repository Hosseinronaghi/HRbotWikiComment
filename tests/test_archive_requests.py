import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock
from tempfile import TemporaryDirectory
from archive_requests import requests_for, OWNER, TTL, QUEUE
from activity import waiting_days, inactive
from test_publication import Fake, row, MESSAGE, INTRO, OTHER
from test_activity import NOW, page, revision, timedelta
from release import prepare
from verified_move import select

asked = "== پرسش ==\nسلام [[کاربر:الف]] 12:00, 1 May 2025 (UTC)\n"
answered = asked + ":پاسخ [[کاربر:Hosseinronaghi|حسین]] 14:00, 1 May 2025 (UTC)\n"


class RequestTests(TestCase):
    def test_wait(self):
        self.assertEqual(waiting_days(asked),60)
        self.assertEqual(waiting_days(asked + ":پاسخ [[کاربر:ب]] 14:00, 1 May 2025 (UTC)"),60)
        self.assertEqual(waiting_days(answered),30)
        self.assertEqual(waiting_days(answered+":پیام جدید"),60)
        self.assertEqual(waiting_days(answered+":سلام [[کاربر:ب]] 15:00, 1 May 2025 (UTC)"),60)
        self.assertEqual(waiting_days(MESSAGE),60)

    def test_sixty(self):
        wiki=Mock()
        for days, expected in [(59,False),(60,True)]:
            wiki.call.return_value=page(revision(9,timedelta(days=days),MESSAGE))
            self.assertEqual(bool(inactive(wiki,[row()],NOW,days=60)),expected)

    def test_reader(self):
        wiki=Mock()
        record=dict(title=QUEUE,missing=True)
        wiki.call.return_value=dict(query=dict(pages=[record]))
        self.assertEqual(requests_for(wiki),{})
        del record["missing"]
        key=row()["fingerprint"]
        content=json.dumps(dict(version=1,requests=[dict(key=key,at=50)]))
        rev=dict(user=OWNER,userid=530840,slots=dict(main=dict(content=content)))
        record["revisions"]=[rev]
        self.assertEqual(requests_for(wiki,51),{key:50})
        self.assertEqual(requests_for(wiki,50+TTL),{})
        rev["user"]="SomeoneElse"
        self.assertEqual(requests_for(wiki,51),{})

    def test_manual_match_and_no_early_copy(self):
        wiki=Fake()
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            rows=[row(),dict(row(OTHER),title="دیگر")]
            (out/"archive-plan.json").write_text(json.dumps(rows))
            key=rows[0]["fingerprint"]
            wiki.call=Mock(return_value=page(revision(9,timedelta(days=1),INTRO+MESSAGE+OTHER)))
            chosen=list(select(out,True,True,wiki,{key:50}))
            self.assertEqual(chosen,[rows[0]])
            pages=prepare(wiki,out,"5",{key})["changes"]
            self.assertIn(MESSAGE.strip(),pages[0]["text"])
            self.assertNotIn(OTHER,pages[0]["text"])
            self.assertFalse(list(select(out,True,True,wiki,{"stale":50})))

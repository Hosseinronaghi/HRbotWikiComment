"""A historical edit must neither block unrelated moves nor authorize deletion."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
from test_publication import Fake, INTRO, MESSAGE, OTHER, row
from publication import SOURCE, inventory, fingerprint, parts, wrap
from release import prepare, apply, save_plan
import toolforge_cycle as tc


class EditedArchive(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.w=Fake()
        self.w.rights={"edit","createtalk"}
        self.a=row()
        self.b=dict(row(OTHER),title="دیگر")
        self.save([self.a])
        self.publish()
        self.title=self.w.calls[0]
        self.changed=MESSAGE.replace("متن","پیوند اصلاح‌شده")
        self.w.db[self.title]["text"]=self.w.read(self.title)["text"].replace(MESSAGE,self.changed)
        self.save([self.a,self.b])

    def save(self,rows):
        (self.root/"archive-plan.json").write_text(json.dumps(rows))

    def publish(self):
        p=prepare(self.w,self.root,"5")
        apply(self.w,self.root,save_plan(self.root,p),"5",0)
        return p

    def test_preserve_edit_and_append(self):
        self.assertIn(self.a["fingerprint"],self.publish()["skipped"])
        self.assertIn(self.changed,self.w.read(self.title)["text"])
        self.assertNotIn(MESSAGE,self.w.read(self.title)["text"])
        self.assertFalse(prepare(self.w,self.root,"5")["changes"])
        with self.assertRaises(ValueError):
            prepare(self.w,self.root,"organize",[self.a["fingerprint"]])
        self.assertNotIn(SOURCE,self.w.calls)

    def test_edited_body_is_not_a_second_copy(self):
        self.save([row(self.changed)])
        self.assertFalse(prepare(self.w,self.root,"5")["changes"])
        self.w.db[SOURCE]["text"]=INTRO+self.changed
        with self.assertRaises(ValueError):
            prepare(self.w,self.root,"move",[fingerprint(self.changed)])

    def test_duplicate_and_broken_markers_still_stop(self):
        self.w.db[self.title+"0"]=dict(self.w.db[self.title])
        with self.assertRaisesRegex(ValueError,"Duplicate archive"):
            inventory(self.w)
        del self.w.db[self.title+"0"]
        self.w.db[self.title]["text"]=wrap(5,"damaged")
        with self.assertRaisesRegex(ValueError,"Malformed archive"):
            inventory(self.w)

    def test_manual_cycle(self):
        keys={r["fingerprint"]:100 for r in (self.a,self.b)}
        def live(w,out,task,selected):
            return prepare(w,out,task,selected)
        (self.root/"complete.json").write_text("{}")
        with patch.multiple(tc,ROOT=self.root,OUT=self.root,snapshot=Mock(return_value={}),
                            requests_for=Mock(return_value=keys),live_plan=live), patch("builtins.print"):
            preview=tc.cycle(self.w,False,"5")
            self.assertEqual(preview["matched"],1)
            self.assertFalse((self.root/"archive-receipts.json").exists())
            result=tc.cycle(self.w,True,"5")
        self.assertEqual(result["discussions"],1)
        self.assertEqual(result["tasks"]["5"]["pending"],0)
        self.assertIn(self.changed,self.w.read(self.title)["text"])
        self.assertIn(MESSAGE,self.w.read(SOURCE)["text"])
        self.assertNotIn(OTHER,self.w.read(SOURCE)["text"])
        self.assertEqual(json.loads((self.root/"archive-receipts.json").read_text()),
                         {self.b["fingerprint"]:{"at":100,"revision":10}})

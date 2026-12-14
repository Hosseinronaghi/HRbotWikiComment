import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from batch import process, cached
from bot import sections
from dashboard import apply, render
from threads import metadata, movements, participation, role
from review import classify_rows
from revision_sections import inspect_pair

STAMP = "۱۲:۳۴، ۱ مه ۲۰۲۴ (UTC)"
MSG = "درباره نام این مقاله پرسشی دارم [[کاربر:الف|<b>نام مستعار</b>]] " + STAMP


class Threads(unittest.TestCase):
    def test_owner_and_ping(self):
        info = metadata("{{پینگ|ب|پ}} " + MSG, "بحث کاربر:ج/بایگانی ۱")
        self.assertEqual(info["author"], "الف")
        self.assertEqual(info["recipients"], ["ب","پ"])
        self.assertEqual(info["page_owner"], "ج")

    def test_mention_not_signature(self):
        self.assertIsNone(metadata("[[کاربر:ب]] درخواست داده است "+STAMP)["author"])

    def test_subthreads(self):
        info = metadata("== موضوع ==\n{{بسته}}\n=== پاسخ ===\n<nowiki>=== نمونه ===</nowiki>\n{{پایان بسته}}")
        self.assertEqual(info["closure"], "closed")
        self.assertEqual(info["children"], [dict(level=3,title="پاسخ")])

    def test_lead(self):
        self.assertEqual([x[0] for x in sections(MSG+"\n== جدید ==\nمتن")], ["","جدید"])
        self.assertEqual(list(sections("{{راهنما}}")), [])

    def test_signed_delta(self):
        edit = {"user":"الف", "timestamp":"2024-05-01T12:34:30Z"}
        self.assertEqual(role(participation([MSG], []), edit), "signed-contribution")
        self.assertEqual(role(participation([MSG], [MSG]), edit), "no-new-signature")
        self.assertEqual(role(participation([MSG], []), dict(edit,user="ب")), "unverified-signature")
        self.assertIn("lead_text", inspect_pair("", MSG))

    def test_archive(self):
        def row(n):
            return dict(thread=metadata(MSG), title="سلام", wikitext=MSG,
                        origins=[dict(source="بحث کاربر:الف/بایگانی "+str(n))])
        previous,_ = movements([row(1)], {})
        self.assertEqual(movements([row(2)], previous)[1][0]["kind"], "possible-move")
        self.assertEqual(movements([row(1)], previous)[1], [])


class Local(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root/"task6-cache.sqlite"

    @patch("batch.fetch", return_value={0:"",1:MSG,2:"== بعدی ==\n"+MSG})
    def test_resume(self, fetch):
        edits = [dict(revid=1),dict(revid=2)]
        for _ in range(2):
            self.assertEqual(process(edits,self.db,1,0), [])
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(len(cached(self.db)),2)

    @patch("batch.fetch", return_value={0:"",1:False})
    def test_hidden(self, fetch):
        process([dict(revid=1)],self.db,1,0)
        self.assertTrue(cached(self.db)[1]["hidden"])

    @patch("batch.fetch",side_effect=RuntimeError)
    def test_finite_failure(self, fetch):
        self.assertEqual(process([dict(revid=1)],self.db,1,0),[1])
        self.assertEqual(fetch.call_count,2)

    def test_offline_review(self):
        rows = [dict(fingerprint="one", title="</script><script>attack()", wikitext=MSG,
                     revision=1, thread=metadata(MSG), suggested_category="گوناگون")]
        classify_rows(rows,None,self.db)
        render(self.root,rows)
        self.assertNotIn("</script><script>attack()", (self.root/"review.html").read_text(encoding="utf-8"))
        (self.root/"archive-plan.json").write_text(json.dumps(rows),encoding="utf-8")
        file = self.root/"corrections.json"
        file.write_text(json.dumps({"scope":"45","labels":{"one":"مقاله‌ها"}}),encoding="utf-8")
        self.assertEqual(apply(file,self.root),1)
        self.assertEqual(classify_rows(rows,None,self.db)[0]["category"],"مقاله‌ها")
        file.write_text(json.dumps({"scope":"45","labels":{"stale":"مقاله‌ها"}}),encoding="utf-8")
        with self.assertRaises(ValueError):
            apply(file,self.root)


class EdgeCases(unittest.TestCase):
    def test_local_clock(self):
        text = "[[ویژه:Contributions/الف|<span>[الف]</span>]]&nbsp;۲ مهر ۱۴۰۳، ساعت ۱۰:۰۰ (ایران) "+STAMP
        self.assertEqual(metadata(text)["author"], "الف")

    def test_quoted_signature(self):
        self.assertIsNone(metadata("<blockquote>"+MSG+"</blockquote>")["author"])

    def test_no_misleading_mention(self):
        self.assertEqual(metadata("[[کاربر:الف]]: "+MSG.replace("کاربر:الف","کاربر:ب"))["recipients"], ["الف"])

    def test_empty_lead(self):
        self.assertEqual([x[0] for x in sections("== الف ==\n"+MSG)], ["الف"])

    def test_replay_cache(self):
        from batch import cached
        with TemporaryDirectory() as temp:
            path = Path(temp)/"cache"
            with patch("batch.fetch", return_value={0:"",1:MSG}):
                process([dict(revid=1)],path)
            self.assertIn("الف",cached(path)[1]["signers"])

    def test_quoted_ping_ignored(self):
        info = metadata("<nowiki>{{پینگ|ب}}</nowiki> {{پینگ|ج}} "+MSG)
        self.assertEqual(info["recipients"], ["ج"])

    @patch("revision_sections.revision_pair", return_value=("", "== اصلی ==\n=== زیربخش ===\n"+MSG))
    @patch("revision_sections.time.sleep")
    def test_nested_hint(self, sleep, pair):
        from revision_sections import resolve
        with TemporaryDirectory() as temp:
            edit = dict(revid=3,comment="/* زیربخش */")
            pair.return_value = ("== اصلی ==\n", "== اصلی ==\n=== زیربخش ===\n"+MSG)
            results = list(resolve([edit],Path(temp)/"cache",1,enrich=True))
            self.assertEqual(results[0]["resolved_section"], "اصلی / زیربخش")


class Pipeline(unittest.TestCase):
    def test_end_to_end_offline(self):
        # A local fixture must not call the live API, even in a subprocess.
        import os
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/"sitecustomize.py").write_text("""
import requests

def offline(self, method, url, **kwargs):
    params = kwargs["params"]
    title = "بحث کاربر:Hosseinronaghi"
    body = "== سلام ==\\nدرخواست عکس [[کاربر:Hosseinronaghi|امضا]] 12:00, 1 May 2024 (UTC)"
    if params.get("list") == "usercontribs":
        data = {"usercontribs":[dict(revid=12,parentid=0,ns=3,pageid=4,title=title,
                  comment="/* سلام */",user="Hosseinronaghi",timestamp="2024-05-01T12:00:00Z")]}
    elif params.get("list") == "allpages":
        data = {"allpages":[]}
    elif params.get("prop") == "info":
        data = {"pages":[dict(title=title,lastrevid=12)]}
    elif params.get("prop") == "revisions":
        data = {"pages":[dict(title=title,revisions=[dict(revid=12,slots={"main":{"content":body}})])]}
    else:
        raise AssertionError(params)
    class Result:
        def raise_for_status(self): pass
        def json(self): return {"query":data}
    return Result()
requests.Session.request = offline
""",encoding="utf-8")
            env = dict(os.environ, PYTHONPATH=tmp+os.pathsep+os.environ.get("PYTHONPATH",""))
            result = subprocess.run([sys.executable,str(root/"run_all.py")], env=env, cwd=tmp,
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            out = directory/"output"
            for name in ("review.html","task6/review.html","task6/report.json"):
                self.assertTrue((out/name).is_file())
            data = json.loads((out/"task6/report.json").read_text(encoding="utf-8"))
            self.assertEqual(data["participation"], {"signed-contribution":1})


class LineBoundaries(unittest.TestCase):
    def test_unicode_separators_are_not_wiki_headings(self):
        for sep in ("\u2028","\u2029","\x85","\v"):
            old = "== الف ==\nیک"+sep+"دو\n== ب ==\nقدیم"
            r = inspect_pair(old, old.replace("قدیم", "تازه"))
            self.assertEqual(r["candidates"], ["ب"])
            self.assertEqual(r["excerpt"], "تازه")


class ArchiveGroups(unittest.TestCase):
    def test_exact_signed_copy(self):
        from task6 import build_index
        base = dict(revid=1, ns=3, title="بحث کاربر:الف", resolved_section="موضوع",
                    opening="2025-01-01", excerpt=MSG, fingerprint="same", timestamp="2025-01-02T00:00:00Z")
        copy = dict(base, revid=2, title="بحث کاربر:الف/بایگانی ۱")
        rows = build_index([base,copy])
        self.assertEqual(len(rows),1)
        self.assertEqual(set(rows[0]["revisions"]),{1,2})
        other = build_index([base,dict(copy,title="بحث کاربر:ب")])
        self.assertEqual(len({r["_fingerprint"] for r in other}),2)

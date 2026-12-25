import json
from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from test_publication import Fake, row, INTRO, MESSAGE, OTHER
from publication import AWARDS, AWARD_PAGE, SOURCE, parts, fingerprint
from release import prepare, apply, save_plan
import gallery


class VerifiedMoves(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.w = Fake()
        self.award = dict(row(), category=AWARDS, status="keep")
        self.put("archive-plan", [self.award])
        self.put("awards", [self.award])

    def put(self, name, rows):
        (self.out/(name+".json")).write_text(json.dumps(rows))

    def plan(self, task):
        keys = [fingerprint(MESSAGE)] if task == "move" else []
        return save_plan(self.out, prepare(self.w, self.out, task, keys))

    def run_task(self, task):
        return apply(self.w, self.out, self.plan(task), task, 0)

    def test_award_survives_refresh(self):
        with self.assertRaises(ValueError):
            self.plan("move")
        self.run_task("4")
        key = self.plan("move")
        apply(self.w, self.out, key, "move")
        self.assertEqual(self.w.read(SOURCE)["text"], INTRO+OTHER)
        self.assertEqual(apply(self.w, self.out, key, "move"), (0, 0))
        self.put("awards", [])
        self.assertFalse(prepare(self.w, self.out, "4")["changes"])
        self.put("awards", [dict(row(OTHER), category=AWARDS, revision=11)])
        self.run_task("4")
        cards = gallery.stored(parts(4, self.w.read(AWARD_PAGE)["text"])[1])
        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[fingerprint(MESSAGE)]["revision"], 9)

    def test_tampered_award(self):
        self.run_task("4")
        key = self.plan("move")
        page = self.w.db[AWARD_PAGE]
        page["text"] = page["text"].replace(MESSAGE, "partial")
        with self.assertRaises(ValueError):
            apply(self.w, self.out, key, "move")
        self.assertNotIn(SOURCE, self.w.calls)

    def test_exclusions(self):
        self.run_task("4")
        for change in (dict(review=True), dict(revision=3), dict(source=SOURCE+"/بایگانی ۱")):
            self.put("archive-plan", [dict(self.award, **change)])
            with self.assertRaises(ValueError):
                self.plan("move")
        self.assertNotIn(SOURCE, self.w.calls)

    def test_selection(self):
        from verified_move import select
        self.assertEqual(list(select(self.out)), [])
        self.assertEqual(list(select(self.out, awards=True)), [])  # subsection
        self.put("archive-plan", [dict(row(OTHER), category=AWARDS, status="keep")])
        self.assertEqual(len(list(select(self.out, awards=True))), 1)
        self.put("archive-plan", [row()])
        self.assertEqual(list(select(self.out, discussions=True)), [])
        closed = "== عنوان ==\n{{بسته}}\nپیام\n{{پایان بسته}}\n"
        self.put("archive-plan", [row(closed)])
        self.assertEqual(len(list(select(self.out, discussions=True))), 1)
        for text in (closed+"reply", closed.replace("پایان بسته", "archive bottom"),
                     closed.replace("{{بسته}}", ""), closed.replace("{{بسته}}", "مثال {{بسته}}")):
            self.put("archive-plan", [row(text)])
            self.assertFalse(list(select(self.out, discussions=True)))

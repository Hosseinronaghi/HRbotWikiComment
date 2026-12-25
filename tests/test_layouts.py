from unittest import TestCase
from unittest.mock import patch
from personal_gallery import build
from discussion_layouts import archive_page, records, overview, INDEX, index_page
from test_publication import row, AWARDS


class LayoutTests(TestCase):
    def test_restore(self):
        text = "== گفتگو ==\nپاسخ"
        wrapped = archive_page("home","root","فنی",1,[1,3],text,1)
        self.assertEqual(records(wrapped),text)
        self.assertEqual(records(text),text)
        self.assertIn("root/فنی/3",wrapped)
        with self.assertRaises(ValueError):
            records(wrapped.replace("records end","broken"))

    def test_index(self):
        text = overview(INDEX,{"فنی":{1:100,2:2}},"root",110)
        self.assertIn("۱۰۲</div>",text)
        self.assertIn("گروه گفتگو</div>",text)
        self.assertIn("root/فنی/2",text)
        self.assertIn("صفحهٔ قبل",index_page("root","فنی",2,[1,2],"|-"))

    def test_missing_scope(self):
        for name in ("A|B","X/Y","User:A","X]]",""):
            with self.assertRaises(ValueError):
                build(name)

    @patch("personal_gallery.classify_rows",return_value=[dict(row(),category=AWARDS)])
    @patch("personal_gallery.analyze_page",return_value=(1,[row()]))
    @patch("personal_gallery.query",side_effect=[{"query":{"users":[dict(name="Example",userid=2)]}},
                                               {"query":{"pages":[{}]}}])
    def test_isolated(self,query,analyze,classify):
        result=build("Example",False)
        self.assertNotIn("Hosseinronaghi",result["text"])
        self.assertIn("کاربر:Example",result["text"])
        self.assertFalse(classify.call_args.args[2].exists())
        analyze.assert_called_once_with("بحث کاربر:Example")

    def test_shared_header(self):
        from page_header import MARKER
        from gallery import render, stored
        from discussion_layouts import ARCHIVE
        card = row()
        pages = [render([card]), overview(ARCHIVE,{"فنی":{1:5}},"home"),
                 overview(INDEX,{"فنی":{1:100}},"home",110)]
        for page, title, guide in zip(pages, ["نشان‌های دوستان","بایگانی موضوعی بحث‌ها","مشارکت در گفتگوها"],
                                      ["از دوستانی","متن کامل پیام‌های","مشارکت‌های من"]):
            self.assertEqual(page.count(MARKER),1)
            self.assertIn("background:#E3EDF7;color:#243B53",page)
            self.assertIn("border:1px solid #C2D3E5",page)
            self.assertIn("color:#455A70;line-height:1.9",page)
            self.assertIn("border-top:1px solid #C8D8E8",page)
            self.assertLess(page.index("border-top:1px solid"),page.index("color:#315C89"))
            self.assertNotIn("#edca84",page)
            self.assertEqual(page.count(guide),1)
            self.assertLess(page.index(title),page.index(guide))
            self.assertLess(page.index(guide),page.index("border-top:1px solid"))
        self.assertEqual(stored(pages[0])[card["fingerprint"]]["wikitext"],card["wikitext"])

    def test_existing_talk_navigation(self):
        from discussion_layouts import talk_header
        from publication import ROOT, AWARD_PAGE, ARCHIVE_HOME
        args = (AWARD_PAGE, ARCHIVE_HOME, ROOT)
        message = "== گفتگوها ==\n[[کاربر:Hosseinronaghi/گفتگوها|گفتگوها]]"
        current = talk_header(message, *args)
        self.assertIn(f"[[{ROOT}|مشارکت در گفتگوها]]",current)
        old = current.replace("|مشارکت در گفتگوها]]","|گفتگوها]]",1)
        self.assertEqual(talk_header(old,*args),current)
        self.assertTrue(current.endswith(message))
        self.assertEqual(talk_header(current,*args),current)
        with self.assertRaises(ValueError):
            talk_header(old.replace("نمایهٔ موضوعی","دستی",1),*args)
        self.assertIn(">مشارکت در گفتگوها</div>",overview(INDEX,{"فنی":{1:8}},ROOT,9))

    def test_index_guides(self):
        from discussion_layouts import ARCHIVE
        for theme, guide in [(ARCHIVE, "متن کامل پیام‌های"), (INDEX, "تفاوت آن با نسخهٔ قبلی")]:
            page = overview(theme, {"فنی":{1:5,2:2}}, "home")
            self.assertLess(page.index(theme),page.index(guide))
            self.assertLess(page.index(guide),page.index("mw-collapsible"))
            self.assertIn('class="mw-collapsible-content"><div style="display:flex;',page)

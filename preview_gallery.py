"""PAWS gallery preview. No login or edits."""
from pathlib import Path
from tempfile import TemporaryDirectory
from bot import collect
from manual import rendered
from publication import awards
from release import encoded, write
from task4_runner import bodies
from wiki_client import Wiki


def preview():
    from IPython.display import HTML, display
    wiki = Wiki()
    try:
        with TemporaryDirectory() as folder:
            out = Path(folder)
            write(out/"awards.json", encoded(collect(4)))
            skipped = []
            page, = awards(wiki, out, skipped)
        old, new = bodies(page["before"]["text"]), bodies(page["text"])
        print("نشان‌ها", sum(new.values()), "کنارگذاشته", len(skipped))
        if old-new:
            print("هشدار: متن بعضی نشان‌های قبلی تغییر کرده یا موجود نیست. انتشار خودکار متوقف خواهد شد.")
        # The sandbox deliberately disables wiki scripts. Expand all groups for reading.
        page["text"] = page["text"].replace('class="mw-collapsible mw-collapsed"',
                                           'class="mw-collapsible"')
        display(HTML(rendered(wiki, page)))
    finally:
        wiki.session.close()

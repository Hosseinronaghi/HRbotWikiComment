"""Read-only PAWS dashboard. The operator publishes in Wikipedia's editor."""
import difflib
import html
from pathlib import Path
import re
from urllib.parse import urlencode

from publication import digest, read, require
from publish import Offline, live_plan
from release import encoded, prepare, write
from wiki_client import Wiki

SITE = "https://fa.wikipedia.org"
TASKS = {"4": "نشان‌ها", "5": "بایگانی موضوعی", "6": "نمایهٔ مشارکت‌ها"}
esc = html.escape


def rendered(client, page):
    result = client.call("parse", title=page["title"], text=page["text"],
                         contentmodel="wikitext", prop="text|headhtml",
                         preview=1, disableeditsection=1, useskin="vector-2022")["parse"]
    head = re.sub(r"<head[^>]*>", '<head><base href="https://fa.wikipedia.org/">',
                  result["headhtml"], count=1, flags=re.I)
    body = (head + '<style>body{direction:rtl;background:white;color:#202122;'
            'padding:18px;margin:0;line-height:1.9}img{max-width:100%}</style>'
            '<main dir="rtl" class="mw-body-content"><h1>' + esc(page["title"]) +
            '</h1>' + result["text"] + '</main></body></html>')
    return '<iframe sandbox="" style="width:99%;height:650px" srcdoc="'+esc(body)+'"></iframe>'


def editor(page):
    title = page["title"]
    url = SITE+"/w/index.php?"+urlencode(dict(title=title, action="edit", veswitched=1))
    code = """<!doctype html><html dir="rtl"><meta charset="UTF-8">
<style>body{font:15px sans-serif;margin:5px;color:#202122;background:white}
button{background:#14634d;color:white;border:none;border-radius:6px;padding:9px 16px;
font:inherit;cursor:pointer}textarea{box-sizing:border-box;width:100%;margin-top:8px;
border:1px solid #a2a9b1;padding:10px;font:15px/1.8 monospace;height:240px}</style>
<button id="copy">کپی ویکی‌کد</button> <span id="status">یا متن را انتخاب و کپی کنید.</span>
<textarea readonly id="code" dir="rtl">""" + esc(page["text"]) + """</textarea>
<script>
document.getElementById("copy").onclick=async()=>{
 const field=document.getElementById("code"), msg=document.getElementById("status");
 field.focus(); field.select();
 try {
  if(!document.execCommand("copy")) await navigator.clipboard.writeText(field.value);
  msg.textContent="کپی شد";
 } catch(e) {msg.textContent="متن انتخاب شد. Ctrl+C یا ⌘C را بزنید.";}
};
</script></html>"""
    return ('<div dir="rtl"><a target="_blank" rel="noopener noreferrer" href="'+esc(url)+
            '">باز کردن ویرایشگر ویکی‌پدیا در زبانهٔ جدید</a></div>'
            '<iframe style="width:99%;height:315px;border:0" sandbox="allow-scripts" '
            'allow="clipboard-write" srcdoc="'+esc(code)+'"></iframe>')


class Manual:
    def __init__(self, out="output", client=None):
        self.out = Path(out)
        self.client = client or Wiki()
        self.log = self.out/"manual"/"verified.json"
        self.task = None
        self.pages = []
        self.local = True

    def load(self, task, local=False):
        self.pages = []
        require(task in TASKS, "Invalid task")
        self.task, self.local = task, local
        plan = (prepare(Offline(), self.out, task) if local else
                live_plan(self.client, self.out, task, []))
        self.pages = plan["changes"]
        if not local:
            write(self.out/"manual"/(task+".json"), encoded(plan))
        return len(plan["skipped"])

    def check(self, page):
        require(not self.local and page in self.pages, "ابتدا طرح را از روی ویکی بسازید")
        current = self.client.read(page["title"])
        if current["text"] == page["text"]:
            log = read(self.log) if self.log.exists() else {}
            log[page["title"]] = dict(task=self.task, revision=current["rev"],
                                      digest=digest(page["text"]))
            write(self.log, encoded(log))
            return True
        require(current == page["before"],
                "مقصد تغییر کرده است. پیش از ادامه طرح را دوباره بسازید.")
        return False


def show(out="output", client=None):
    import ipywidgets as w
    from IPython.display import HTML, display
    app = Manual(out, client)
    task = w.ToggleButtons(options=[(k+" · "+v,k) for k,v in TASKS.items()])
    load = w.Button(description="بررسی مقصدها",button_style="primary")
    local = w.Button(description="فقط گزارش محلی")
    select = w.Dropdown(options=[],layout=w.Layout(width="98%"))
    summary, status = w.HTML(), w.HTML()
    preview = w.Button(description="پیش‌نمایش ویکی")
    diff = w.Button(description="تفاوت دو نسخه")
    copy = w.Button(description="کپی و پیوند ویرایش",button_style="info")
    verify = w.Button(description="بررسی پس از ذخیره",button_style="success")
    panel = w.Output()
    backup = w.Textarea(layout=w.Layout(width="100%",height="240px"))
    fallback = w.Accordion(children=[backup],selected_index=None,layout=w.Layout(display="none"))
    fallback.set_title(0,"کپی دستی در صورت محدودیت مرورگر · Ctrl+A و Ctrl+C")
    done = set()

    def note(text):
        status.value = '<div dir="rtl">'+esc(str(text))+'</div>'

    def reset(*_):
        app.pages = []
        done.clear()
        select.options = []
        summary.value = ""
        clear()
        note("برای شروع، مقصدها را بررسی کنید. گزارش محلی مقصدها را خالی فرض می‌کند.")

    def hide_code():
        fallback.layout.display = "none"
        fallback.selected_index = None
        backup.value = ""

    def clear(*_):
        hide_code()
        panel.clear_output()
        status.value = ""
        preview.disabled = diff.disabled = not bool(app.pages)
        verify.disabled = copy.disabled = app.local or not app.pages or select.value in done

    def options(i=0):
        select.options = [(("✓ " if n in done else "")+str(n+1)+" · "+p["title"],n)
                          for n,p in enumerate(app.pages)]
        if app.pages:
            select.value = i
        clear()

    def action(button):
        hide_code()
        panel.clear_output()
        note("در حال بررسی…")
        try:
            if button in (load,local):
                reset()
                note("در حال آماده‌سازی…")
                skipped = app.load(task.value,button is local)
                options()
                summary.value = ('<div dir="rtl">'+("گزارش محلی" if app.local else "طرح بر اساس مقصدهای ویکی")+
                                 f' | تعداد صفحه‌ها {len(app.pages)} | موارد کنارگذاشته‌شده {skipped}</div>')
                note("صفحه را انتخاب کنید." if app.pages else "تغییری لازم نیست.")
                return
            i = select.value
            page = app.pages[i]
            if button is preview:
                content = rendered(app.client,page)
                note("نمایش با موتور ویکی‌پدیای فارسی، بدون ذخیره")
            elif button is diff:
                lines = difflib.unified_diff(page["before"]["text"].splitlines(),
                                             page["text"].splitlines(),lineterm="")
                content = '<pre dir="rtl" style="max-height:430px;overflow:auto;white-space:pre-wrap">'+esc("\n".join(lines))+'</pre>'
                note("خطوط افزوده با + و خطوط حذف‌شده با −")
            else:
                if app.check(page):
                    done.add(i)
                    options(next((j for j in range(len(app.pages)) if j not in done),i))
                    note(f"تطبیق و ثبت شد · {page['title']} · {len(done)} از {len(app.pages)}")
                    return
                if button is verify:
                    note("هنوز متن پیشنهادی در ویکی دیده نمی‌شود.")
                    return
                content = editor(page)
                backup.value = page["text"]
                fallback.layout.display = "block"
                note("متن کامل صفحه است. پیش از ذخیره، تفاوت را در ویکی بررسی کنید.")
            with panel:
                display(HTML(content))
        except Exception as exc:
            note(str(exc))

    task.observe(reset,names="value")
    select.observe(clear,names="value")
    for b in (load,local,preview,diff,copy,verify):
        b.on_click(action)
    reset()
    box = w.VBox([w.HTML('<h3 dir="rtl">انتشار دستی گفتگوها و نشان‌ها</h3>'),
                  task,w.HBox([load,local]),summary,select,
                  w.Box([preview,diff,copy,verify],layout=w.Layout(flex_flow="row wrap")),
                  status,panel,fallback])
    display(box)
    return box

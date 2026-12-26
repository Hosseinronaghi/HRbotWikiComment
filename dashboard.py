"""Generate offline review pages and import explicit JSON corrections."""
import argparse
import json
from pathlib import Path
from detection import CATEGORIES
from review import record_updates

HTML = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>بازبینی گفتگوها</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1120px;background:#f1f5f8;color:#182f42;font:16px/1.9 Tahoma,sans-serif;padding:22px}
header{border-top:5px solid #138675}h1{font-size:25px}nav,footer{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:15px 0}
input,button,select{max-width:100%;font:inherit;border:1px solid #bbcbd6;border-radius:8px;background:white;color:inherit;padding:5px 12px}
button{cursor:pointer;background:#125c59;color:white}button:disabled{opacity:.45}input{flex:1;min-width:175px}
article{border:1px solid #dfe7ed;border-radius:12px;background:white;padding:16px 21px;margin:12px 0;overflow-wrap:anywhere}
h2{font-size:17px;margin:0}a{color:#175e96}small{color:#4b6175}p{margin:8px 0}strong{color:#126454}
@media(prefers-color-scheme:dark){body{background:#0d1925;color:#e3edf4}article,input,select{background:#192d3e;border-color:#345062}small{color:#bfced9}a,strong{color:#72dfd1}}
</style>
<header><h1 id="heading"></h1>اصلاح‌ها را دانلود کنید و فایل را در PAWS وارد کنید. تغییرهای دانلودنشده با بستن صفحه از دست می‌روند.</header>
<nav><input id="q" placeholder="جست‌وجوی عنوان، متن یا کاربر"><select id="state"><option value="">همه</option><option value="review">نیازمند بازبینی</option><option value="closed">بسته‌شده</option><option value="unknown">بدون عنوان</option><option value="edited">اصلاح‌شده</option><option value="audit">کنارگذاشته‌شده</option><option value="signed">مشارکت امضاشده</option><option value="candidate">مشارکت احتمالی</option><option value="moved">چند محل</option></select>
<select id="cat"><option value="">همهٔ موضوع‌ها</option></select><button id="download">دانلود اصلاحات</button></nav>
<footer><button id="prev">قبلی</button><span id="count"></span><button id="next">بعدی</button></footer>
<main></main><script>
const {rows,categories,scope}=DATASET, el=id=>document.getElementById(id), edits=new Map();
let page=0;
el('heading').textContent=scope==='6'?'نمایهٔ مشارکت‌ها · وظیفهٔ ۶':'نشان‌ها و گفتگوها · وظایف ۴ و ۵';
if(scope==='45')for(const v of ['audit','candidate','signed'])el('state').querySelector('[value="'+v+'"]').remove();
for(const c of categories)el('cat').add(new Option(c,c));
function add(parent,tag,value){let node=document.createElement(tag);node.textContent=value;parent.append(node);return node}
function draw(){
 const q=el('q').value.trim().toLowerCase(),s=el('state').value,c=el('cat').value;
 const list=rows.filter(r=>(!c||r.topic===c)&&(!q||[r.title,r.body,r.info].join(' ').toLowerCase().includes(q))&&(!s||(s==='edited'?edits.has(r.id):r[s])));
 const main=document.querySelector('main');main.replaceChildren();
 page=Math.max(0,Math.min(page,Math.ceil(list.length/20)-1));
 el('count').textContent=list.length.toLocaleString('fa-IR')+' مورد · صفحهٔ '+(page+1).toLocaleString('fa-IR');
 el('prev').disabled=!page;el('next').disabled=(page+1)*20>=list.length;
 for(const r of list.slice(page*20,page*20+20)){
  const a=add(main,'article','');add(a,'h2',r.title);add(a,'strong',r.topic+(r.review?' · نیازمند بازبینی':''));
  add(a,'p',r.body);add(a,'small',r.info);const bar=add(a,'nav','');
  if(r.rev){const link=add(bar,'a','مشاهدهٔ منبع');link.href='https://fa.wikipedia.org/wiki/Special:'+(scope==='6'?'Diff/':'PermanentLink/')+Number(r.rev);link.target='_blank';link.rel='noopener noreferrer'}
  if(!r.audit){const select=add(bar,'select','');select.add(new Option('بدون تغییر',''));for(const c of categories)select.add(new Option(c,c));select.add(new Option('لغو اصلاح قبلی','-'));select.value=edits.get(r.id)||'';
  select.onchange=()=>{if(select.value)edits.set(r.id,select.value);else edits.delete(r.id);update()}}
 }update()
}
function update(){el('download').disabled=!edits.size;el('download').textContent='دانلود اصلاحات ('+edits.size+')'}
for(const id of ['q','cat','state'])el(id).oninput=()=>{page=0;draw()};
el('prev').onclick=()=>{page--;draw()};el('next').onclick=()=>{page++;draw()};
el('download').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({scope,labels:Object.fromEntries(edits)})],{type:'application/json'}));a.download='labels-'+scope+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)};draw();
</script></html>"""


STATUS = {
    "signed-contribution":"امضای هم‌زمان با ویرایش", "unverified-signature":"امضای تأییدنشده",
    "no-new-signature":"بدون امضای تازه", "removal-or-empty":"بدون متن افزوده",
    "unchecked":"بررسی‌نشده", "hidden":"متن نسخه پنهان است", "needs-review":"نیازمند بازبینی",
    "matching-transfer":"تطبیق متن مبدأ و مقصد", "possible-comment":"مشارکت احتمالی",
    "pending":"در انتظار دریافت نسخه", "no-addition":"بدون متن افزوده",
    "request-list":"فهرست درخواست‌ها", "cleanup":"ویرایش نگهداری", "blanking":"خالی کردن صفحه",
    "board-maintenance":"رسیدگی به تابلو", "probable-archive-copy":"انتقال احتمالی به بایگانی"
}


def render(out, rows, index=False):
    data = []
    for row in rows:
        meta = row["thread"]
        evidence = row["topic_evidence" if index else "evidence"]
        title = row["section"] if index else row["title"]
        info = ["نویسندهٔ احتمالی " + (meta["author"] or "نامشخص"),
                "مخاطب صریح " + ("، ".join(meta["recipients"]) or "نامشخص"),
                "صاحب صفحه " + (meta["page_owner"] or "—"),
                "زیربخش‌ها " + ("، ".join(h["title"] for h in meta["children"]) or "—")]
        if meta["closure"] != "unknown":
            info.append("بسته‌شده" if meta["closure"] == "closed" else "احتمال بسته‌شدن")
        if index:
            info.append("، ".join(sorted({STATUS.get(d["participation"], d["participation"]) for d in row["details"]})))
        locations = ([loc["page"] for loc in row.get("possible_locations", [])] if index
                     else sorted({o["source"] for o in row.get("origins", [])}))
        if locations:
            info.append("محل ثبت " + "، ".join(locations))
        if row.get("subtopic"):
            info.append("زیرموضوع " + row["subtopic"])
        if evidence.get("intent"):
            info.append("عبارت مؤثر " + evidence["intent"]["phrase"])
        info.extend(evidence["reasons"])
        data.append(dict(id=row["fingerprint"], title=(row["title"]+" · " if index else "")+(title or "بدون عنوان"),
                         topic=row["topic"] if index else row["suggested_category"],
                         rev=row["revisions"][0] if index else row["revision"], body=evidence["first"],
                         review=row["review"] or row.get("topic_review", False), unknown=not title,
                         moved=bool(locations) if index else len(locations)>1,
                         signed=any(d["participation"]=="signed-contribution" for d in row.get("details", [])),
                         closed=meta["closure"] == "closed", info=" · ".join(info)))
    if index:
        for record in json.loads((out/"recheck.json").read_text(encoding="utf-8")):
            data.append(dict(title=record["title"], rev=record["revid"], topic=STATUS.get(record["reason"], record["reason"]),
                             audit=True, candidate=record["verdict"]=="possible-comment", body=record["summary"], info=STATUS.get(record["verdict"], record["verdict"]), review=True))
    payload = json.dumps(dict(rows=data, categories=CATEGORIES, scope="6" if index else "45"),
                         ensure_ascii=False).replace("<", "\\u003c")
    (out/"review.html").write_text(HTML.replace("DATASET", payload), encoding="utf-8")


def apply(file, root=Path("output")):
    payload = json.loads(file.read_text(encoding="utf-8"))
    scope = payload["scope"]
    source = {"6": "task6/topics.json", "45": "archive-plan.json"}[scope]
    rows = json.loads((root/source).read_text(encoding="utf-8"))
    known = {row["fingerprint"]:row for row in rows}
    updates = payload["labels"]
    if not isinstance(updates, dict) or any(k not in known or v not in CATEGORIES + ["-"] for k,v in updates.items()):
        raise ValueError("Invalid or outdated correction file")
    return record_updates(updates, known, root/"task6-cache.sqlite")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    print("تعداد اصلاحات ثبت‌شده", apply(parser.parse_args().file))

"""Optional local UI smoke test. Playwright and Chromium, all network requests mocked."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os

HERE = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
    for who in ("owner","other","wrong-id","talk"):
        page = browser.new_page(viewport={"width":1100,"height":850})
        page.route("**/*",lambda route:route.fulfill(content_type="text/html",body='<!doctype html><meta charset="utf-8"><body dir="rtl" style="font-family:sans-serif"><div id="mw-content-text"><div id="hrbot-panel"></div></div>'))
        page.goto("https://fa.wikipedia.org/wiki/User:Hosseinronaghi/HRBot")
        page.evaluate("""who=>{
          const name=who==='other'?'Other':'Hosseinronaghi', talk=who==='talk';
          const conf={wgUserName:name,wgNamespaceNumber:talk?3:2,wgTitle:talk?name:name+'/HRBot',wgRevisionId:42,wgCurRevisionId:42,wgAction:'view'};
          window.$=f=>f(); window.sent=[]; window.loaded=[]; window.errors=[];
          const now=new Date().toISOString();
          const state={version:1,paused:['5'],first:Math.floor(Date.now()/1000)-1234,
             cycle:{end:now,awards:1,discussions:3,tasks:{4:{edits:1,skipped:0,diffs:[111]},5:{edits:5,skipped:1},6:{edits:8,skipped:0}}},
             scheduled:{slot:Date.now()/1000-1234,phase:'COMPLETE'}};
          window.mw={config:{get:k=>conf[k]},loader:{using:()=>Promise.resolve(),load:x=>loaded.push(x)},
             util:{getUrl:t=>'/wiki/'+t,addCSS:css=>{const s=document.createElement('style');s.textContent=css;document.head.append(s)}},
             notify:x=>errors.push(x),Api:class {
             async get(q){return {curtimestamp:now,query:{userinfo:{id:who==='wrong-id'?1:530840,name},
              pages:q.titles?.split('|').map((title,i)=>i===0?{title,revisions:[{timestamp:now,user:'HRBot',userid:898476,revid:32,slots:{main:{content:'<nowiki>'+JSON.stringify(state)+'</nowiki>'}}}]}:
              i===1&&sent.length?{title,revisions:[{timestamp:now,user:name,userid:530840,revid:44,slots:{main:{content:sent[0].text}}}]}:{title,missing:true})}}}
             async postWithToken(token,q){sent.push(q);return {edit:{result:'Success'}}}
          }};
        }""",who)
        for file in ("HRBot-loader.js","HRBot-loader.js","HRBot.js","HRBot.js"):
            page.add_script_tag(path=str(HERE/file))
        assert page.evaluate("loaded.length")==int(who!="other")
        if who=="owner":
            page.wait_for_selector(".card",timeout=3000)
            assert page.locator(".card").count()==3
            assert page.locator("button.command").count()==8
            for width in (1100,360):
                page.set_viewport_size(dict(width=width,height=850))
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.screenshot(path=f"/tmp/panel-{width}.png",full_page=True)
            page.on("dialog",lambda dialog:dialog.accept())
            page.get_by_role("button",name="پیش‌نمایش").click()
            page.wait_for_selector(".command:disabled",timeout=2000)
            assert page.evaluate("sent.length===1 && sent[0].assertuser==='Hosseinronaghi' && JSON.parse(sent[0].text).action==='preview'")
            assert not page.evaluate("errors")
        else:
            assert not page.locator("button").count()
            assert page.get_by_text("مدیریت ربات").count()==int(who=="talk")
            assert not page.evaluate("sent")
        page.close()
    browser.close()
    print("Panel browser tests OK")

# Offline browser smoke test. Real browser, stub MediaWiki, no network.
from playwright.sync_api import sync_playwright
from pathlib import Path
import json,sys
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=sys.argv[1], args=['--no-sandbox','--disable-gpu','--disable-dev-shm-usage'])
 for width in (390,1366):
  p=b.new_page(viewport={'width':width,'height':840})
  p.route('**/*',lambda r:r.fulfill(body='<html dir="rtl"><body><div id="hrbot-panel"></div></body></html>',content_type='text/html'))
  p.goto('https://fa.wikipedia.org/wiki/User:Example')
  p.evaluate("""() => {
    window.$=window.jQuery=f=>f(); window.jQuery.ajax=async()=>({result:[{type:1,word:'غلط',suggestions:['درست']}],types:{1:{autofix:true,title:'تایپی'}}});
    window.writes=0;window.queue=null;window.rev=30;window.confirm=()=>true;
    const userinfo={id:530840,name:'Hosseinronaghi',groups:['sysop'],rights:['edit']};
    function getPages(q){
      const curtimestamp=new Date().toISOString();
      const pages=q.titles.split('|').map(title=>{
        const isReport=title.endsWith('Panel-status');
        if(!isReport&&(!title.endsWith('ویرایشگر.json')||!window.queue))return {title,missing:true};
        const content=isReport?'<nowiki>'+JSON.stringify({version:1,paused:[],receipts:{},editorVersion:'0.5.0',task8:window.report})+'</nowiki>':JSON.stringify(window.queue);
        return {title,contentmodel:isReport?'wikitext':'json',revisions:[{revid:window.rev,user:isReport?'HRBot':'Hosseinronaghi',userid:isReport?898476:530840,timestamp:curtimestamp,slots:{main:{content}}}]};
      });
      return {curtimestamp,query:{pages,userinfo}};
    }
    
    window.mw={config:{get:k=>({wgDBname:'fawiki',wgUserName:'Hosseinronaghi',wgUserGroups:['sysop'],wgPageName:'آزمون',wgNamespaceNumber:2,wgTitle:'Hosseinronaghi/HRBot',wgAction:'view',wgRevisionId:1,wgCurRevisionId:1})[k]},
      loader:{using:()=>Promise.resolve()},Title:{newFromText:t=>({getPrefixedText:()=>t,getFragment:()=>''})},
      util:{addCSS:s=>{let x=document.createElement('style');x.textContent=s;document.head.append(x)},getUrl:t=>t,addPortletLink:()=>null},
      Api:function(){return {get:async q=>q.titles?.includes('|')?getPages(q):q.meta?{query:{userinfo}}:{query:{pages:[q.titles==='آزمون'?{title:q.titles,ns:0,contentmodel:'wikitext',revisions:[{revid:21,slots:{main:{content:'غلط و غلط'}}}]}:{title:q.titles,missing:true,ns:4}]}},
        post:async()=>({compare:{body:'<tr><td class="diff-addedline">درست</td></tr>'}}),postWithEditToken:async req=>{
          if(req.title.endsWith('ویرایشگر.json')){
            if(window.queue?req.baserevid!==window.rev:!req.createonly)throw Error('race');
            window.queue=JSON.parse(req.text);window.rev++;
          }else window.writes++;return {edit:{result:'Success',newrevid:22}}}}}
    };
  }""")
  p.add_script_tag(path='fawiki-tools.js')
  p.add_script_tag(path='../HRBot.js')
  p.set_default_timeout(3000)
  def click(label):p.get_by_text(label,exact=True).first.click()
  click('بازکردن صف ویرایشگر')
  click('دریافت / انتخاب')
  click('گزارش اشتباه‌یابِ متن ذخیره‌شده')
  p.locator('.fwn-issue select').first.select_option('0')
  p.locator('.fwn-issue input[type=checkbox]').first.check()
  click('اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس')
  click('نمایش تفاوت با نسخهٔ مبنا')
  p.locator('.fwn-confirm input').last.check()

  click('افزودن اصلاح بازبینی‌شده برای HRBot')
  with p.expect_download() as d:click('دریافت بستهٔ HRBot')
  assert json.loads(d.value.path().read_text())['jobs'][0]['edits']==[dict(start=0,old='غلط',value='درست',code=1)]
  click('بررسی آنلاین بدون ویرایش مقاله')
  assert p.evaluate('window.queue.mode')=='preview'
  assert p.get_by_text('ارسال به HRBot',exact=True).count()==0
  for label,action in [('توقف ربات','pause'),('ادامهٔ ربات','resume'),('لغو فرمان','cancel')]:
   click(label)
   assert p.evaluate('window.queue.action')==action
   assert p.evaluate('window.queue.mode')=='preview'
  before=p.evaluate("window.queue.mode='apply';window.queue.action='pause';window.rev")
  for label in ['ادامهٔ ربات','توقف ربات','لغو فرمان']:
   click(label)
   p.get_by_text('این نسخه فقط فرمان پیش‌نمایش وظیفهٔ ۸ را می‌پذیرد.',exact=False).first.wait_for(state='visible')
   assert p.evaluate('window.rev')==before
  assert p.evaluate('window.writes')==0
  click('نمایش تفاوت با نسخهٔ مبنا')
  p.locator('.fwn-confirm input').last.check()
  click('ذخیرهٔ همین صفحه در ویکی‌پدیا')
  assert p.evaluate('window.writes')==1
  diff=p.locator('.fwn-overlay').evaluate('e=>e.scrollWidth-e.clientWidth')
  print(width,'overflow',diff,'handoff and personal save passed')
  assert diff<3
  p.close()
 b.close()

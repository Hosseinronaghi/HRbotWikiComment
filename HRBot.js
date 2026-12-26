// User:Hosseinronaghi/HRBot.js
;(function () {
    'use strict';
    const owner = 'Hosseinronaghi', user = 'کاربر:' + owner, talk = 'بحث کاربر:' + owner;
    const panel = user + '/HRBot', status = 'کاربر:HRBot/Panel-status';
    const request = panel + '-requests.json', archive = panel + '-archive.json';
    const cfg = key => mw.config.get(key);
    const onTalk = cfg('wgNamespaceNumber') === 3 && cfg('wgTitle') === owner;
    const onPanel = cfg('wgNamespaceNumber') === 2 && cfg('wgTitle') === owner + '/HRBot';
    if (location.hostname !== 'fa.wikipedia.org' || cfg('wgUserName') !== owner ||
        cfg('wgAction') !== 'view' || cfg('wgDiffNewId') || !cfg('wgRevisionId') ||
        cfg('wgRevisionId') !== cfg('wgCurRevisionId') || !(onTalk || onPanel) ||
        window.hrbotPanelActive) return;
    window.hrbotPanelActive = true;
    const tasks = {
        4:['نشان‌ها و هدیه‌ها',user + '/نشان‌های دوستان','انتقال همراه پاسخ‌ها و بررسی نسخهٔ مقصد'],
        5:['بایگانی موضوعی بحث‌ها',talk + '/نمایهٔ موضوعی','۳۰ روز پس از پاسخ شما، ۶۰ روز برای بحث بی‌پاسخ'],
        6:['مشارکت در گفتگوها',user + '/گفتگوها','به‌روزرسانی نمایه و پیوند تفاوت ویرایش‌ها']
    };
    const number = n => Number(n).toLocaleString('fa-IR');
    const seconds = t => typeof t === 'number' ? t : Date.parse(t)/1000;
    const date = t => t ? new Date(seconds(t)*1000).toLocaleString('fa-IR',
        {timeZone:'Asia/Tehran',month:'long',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}) : 'ثبت نشده';
    function el(tag, parent, text, cls) {
        const node = document.createElement(tag);
        if (cls) node.className = cls;
        if (text !== undefined) node.textContent = text;
        if (parent) parent.append(node);
        return node;
    }
    function link(parent, text, title) {
        const a = el('a',parent,text);
        a.href = mw.util.getUrl(title);
        return a;
    }
    function button(parent, label, fn, cls) {
        const b = el('button',parent,label,cls);
        b.type = 'button';
        b.addEventListener('click', fn);
        return b;
    }
    function verify(data) {
        const info = data.query.userinfo;
        if (info.id !== 530840 || info.name !== owner) throw Error('حساب کاربری تأیید نشد.');
    }
    // Same standalone controls in HRBot.js and HRBot-archive.js, in either load order.
    function decorate(node, kind) {
        if (!document.getElementById('hrbot-controls-css')) {
            const css = document.createElement('style');
            css.id = 'hrbot-controls-css';
            css.textContent = `
#mw-content-text .hrbot-control{display:inline-flex;align-items:center;justify-content:center;gap:.45em;vertical-align:middle;box-sizing:border-box;min-height:32px;padding:.28em .8em;border:1px solid #c2d3e5;border-radius:10px;background:#e3edf7;color:#254f79;white-space:nowrap;cursor:pointer;text-decoration:none;font-family:inherit;font-weight:600;font-size:.85rem;line-height:1.6;transition:background .15s,border-color .15s}
#mw-content-text .hrbot-archive{margin:.16em .6em}
#mw-content-text .hrbot-control:hover{background:#d4e5f6;border-color:#86a8cc;color:#183f66}
#mw-content-text .hrbot-control:focus-visible{outline:2px solid #36c;outline-offset:3px}
#mw-content-text .hrbot-control:disabled{opacity:.6;cursor:progress}
#mw-content-text .hrbot-control.pending{background:#e2f2ed;border-color:#99c9ba;color:#185848}
#mw-content-text .hrbot-control svg{width:1.14em;height:1.14em;flex:none}
@media(pointer:coarse){#mw-content-text .hrbot-control{min-height:42px}}
`;
            document.head.append(css);
        }
        node.classList.add('hrbot-control');
        const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
        svg.setAttribute('viewBox','0 0 24 24');
        svg.setAttribute('aria-hidden','true');
        const path = document.createElementNS(svg.namespaceURI,'path');
        path.setAttribute('stroke','currentColor');
        path.setAttribute('stroke-width','1.8');
        path.setAttribute('stroke-linejoin','round');
        path.setAttribute('stroke-linecap','round');
        path.setAttribute('fill','none');
        path.setAttribute('d',kind==='settings' ?
            'M10 3V1.8h4V4l3 1.7 2-1 2 3.5-2 1.2v5.2l2 1.2-2 3.5-2-1-3 1.7v2.2h-4V20l-3-1.7-2 1-2-3.5 2-1.2V9.4L3 8.2l2-3.5 2 1L10 4Z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z' :
            'M3 4h18v4H3z M5 8v12h14V8 M10 12h4');
        svg.append(path);
        node.prepend(svg);
    }
    async function init() {
        const api = new mw.Api();
        const base = {action:'query',meta:'userinfo',formatversion:2,assert:'user',assertuser:owner};
        await new Promise(resolve => $(resolve));
        verify(await api.get(base));
        if (onTalk) {

            const content = document.querySelector('#mw-content-text');
            if (content) {
                const nav = el('div');
                nav.style.cssText = 'text-align:end;font-size:.92em;margin:0 0 .6em';
                decorate(link(nav,'مدیریت ربات',panel),'settings');
                content.prepend(nav);
            }
            return;
        }
        const root = document.getElementById('hrbot-panel');
        if (!root) throw Error('جایگاه پنل در صفحه وجود ندارد.');
        mw.util.addCSS(`
#hrbot-panel{--ink:#243b53;--muted:#455a70;--accent:#265889;--edge:#c2d3e5;--paper:#fff;--wash:#e3edf7;line-height:1.75;color:var(--ink);font-size:15px;max-width:1120px;margin-inline:auto!important}
#hrbot-panel *{box-sizing:border-box}
#hrbot-panel .box{padding:1.15rem;border:1px solid var(--edge);background:var(--paper);border-radius:16px;min-width:0}
#hrbot-panel .hero{background:var(--wash);padding:1.5rem}
#hrbot-panel .row{display:flex;align-items:center;gap:.65rem;flex-wrap:wrap}
#hrbot-panel .spread{justify-content:space-between}
#hrbot-panel .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr));gap:12px;margin:12px 0}
#hrbot-panel .card{display:flex;flex-direction:column;gap:.65rem}
#hrbot-panel .card .row{margin-top:auto}
#hrbot-panel .metrics{border-block-start:1px solid var(--edge);margin-top:1.2rem;padding-top:1rem;margin-bottom:0}
#hrbot-panel .title{font-size:1.55em;font-weight:750}
#hrbot-panel .value{font-size:1.12em;font-weight:bold}
#hrbot-panel .small{font-size:.89em;color:var(--muted)}
#hrbot-panel .tag{font-size:.85em;border-radius:20px;padding:.18em .8em;color:var(--accent);background:var(--wash);font-weight:bold}
#hrbot-panel a{color:var(--accent)}
#hrbot-panel button{cursor:pointer;font:inherit;font-weight:600;font-size:.92em;background:var(--paper);border:1px solid var(--edge);color:var(--accent);border-radius:10px;padding:.45em 1em;min-height:40px}
#hrbot-panel button.primary{background:var(--accent);border-color:var(--accent);color:var(--paper)}
#hrbot-panel button:enabled:hover{box-shadow:0 0 0 2px var(--accent)}
#hrbot-panel button:disabled{opacity:.52;cursor:default}
#hrbot-panel details{margin-top:12px}
#hrbot-panel summary{cursor:pointer;font-weight:bold}
#hrbot-panel .notice{margin:.8em 0;white-space:pre-line}
#hrbot-panel .error{color:var(--color-error,#b32424)}
#hrbot-panel .line{padding-block:.65em;border-bottom:1px solid var(--edge)}
#hrbot-panel .line:last-child{border:0}
html.skin-theme-clientpref-night #hrbot-panel{--ink:#eff5fc;--muted:#c0d0e0;--accent:#abd4ff;--edge:#425972;--paper:#182531;--wash:#23384d}
@media(prefers-color-scheme:dark){html.skin-theme-clientpref-os #hrbot-panel{--ink:#eff5fc;--muted:#c0d0e0;--accent:#abd4ff;--edge:#425972;--paper:#182531;--wash:#23384d}}
`);
        let offset = 0, busy = false, previous = '', countdown, next, notice, lastRev = 0;
        const now = () => Math.floor(Date.now()/1000) + offset;
        const query = async () => {
            const data = await api.get({...base,curtimestamp:1,prop:'info|revisions',
                titles:[status,request,archive].join('|'),rvprop:'ids|content|user|userid|timestamp',rvslots:'main'});
            verify(data);
            offset = seconds(data.curtimestamp) - Math.floor(Date.now()/1000);
            function get(title, name, id) {
                const p = data.query.pages.find(x=>x.title===title);
                if (!p || p.invalid || p.redirect) throw Error('عنوان صفحه معتبر نیست.');
                if (p.missing) return null;
                const r = p.revisions[0];
                if (r.user!==name || r.userid!==id || r.userhidden) throw Error('نویسندهٔ صفحه تأیید نشد.');
                const raw = r.slots.main.content;
                return {rev:r.revid,time:seconds(r.timestamp),obj:JSON.parse(raw.replace(/^<nowiki>|<\/nowiki>$/g,''))};
            }
            const s=get(status,'HRBot',898476), r=get(request,owner,530840), q=get(archive,owner,530840);
            if (!s || s.obj.version!==1) throw Error('گزارش ربات در دسترس نیست. وضعیت hrbot-panel را در Toolforge بررسی کنید.');
            const current = s.obj.manual;
            const pending = r && r.rev > (current?.rev || 0) && r.time+1800>now();
            return {s,r,q,pending,locked:pending || current?.phase==='running' || s.obj.scheduled?.phase==='RUNNING'};
        };
        function clock() {
            if (!countdown || !next) return;
            let left = Math.max(0,Math.floor(next-now()));
            countdown.textContent = left ? [Math.floor(left/3600), Math.floor(left/60)%60, left%60]
                .map(n=>n.toLocaleString('fa-IR',{minimumIntegerDigits:2})).join(':') : 'در انتظار گزارش';
        }
        function describe(action) {
            if (action==='preview') return 'پیش‌نمایش هر سه وظیفه';
            if (action==='all') return 'اجرای کامل';
            const name=tasks[action.slice(-1)][0];
            return action.length===1 ? 'اجرای ' + name : (action.startsWith('pause')?'توقف روزانهٔ ':'فعال‌سازی روزانهٔ ')+name;
        }
        async function send(action) {
            if (busy) return;
            const hint = action==='preview' ? 'فقط فرمان و گزارش ثبت می‌شوند.' :
                action.length>3 ? 'این تغییر از نوبت روزانهٔ بعدی اعمال می‌شود.' :
                action==='6' ? 'نمایه در ویکی به‌روز می‌شود.' :
                'بخش‌های واجد شرایط پس از تأیید مقصد از صفحهٔ بحث حذف می‌شوند. اجرای دستی شامل وظیفه‌های متوقف‌شدهٔ انتخابی هم هست.';
            if (!window.confirm(describe(action)+'؟\n'+hint)) return;
            busy=true;
            try {
                const data = await query();
                if (data.locked || lastRev !== (data.r?.rev || 0)) throw Error('وضعیت تغییر کرده است. پنل را تازه کنید.');
                const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
                const result = await api.postWithToken('csrf',{action:'edit',title:request,assert:'user',assertuser:owner,
                    text:JSON.stringify({id,action,at:now()}),summary:'درخواست مدیریت HRBot',watchlist:'nochange',
                    ...(data.r ? {baserevid:data.r.rev,nocreate:1} : {createonly:1,contentmodel:'json'})});
                if (result.edit.result!=='Success') throw Error('ثبت فرمان تأیید نشد.');
                notice.textContent='فرمان ثبت شد. در انتظار بررسی ربات…';
                root.querySelectorAll('button.command').forEach(b=>b.disabled=true);
            } catch (e) { mw.notify(e.message || String(e),{type:'error'}); }
            finally { busy=false; await refresh(true); }
        }
        function render({s,r,q,pending,locked}) {
            const data=s.obj, job=data.manual, daily=data.scheduled, paused=data.paused;
            lastRev=r?.rev || 0;
            const opened=root.querySelector('details')?.open;
            root.replaceChildren();
            const div=(p,t,c)=>el('div',p,t,c);
            const row=p=>div(p,undefined,'row spread');
            const cmd=(p,t,a,primary=false)=>{
                const b=button(p,t,()=>send(a),primary?'command primary':'command');
                b.disabled=!!locked;
            };
            const hero=div(root,undefined,'box hero');
            const top=row(hero);
            const brand=div(top,undefined,'row');
            const icon=div(brand,'HR');
            icon.dir='ltr';
            icon.style.cssText='display:grid;place-items:center;background:var(--accent);color:var(--paper);width:44px;height:44px;border-radius:14px;font:bold 18px system-ui';
            div(brand,'مدیریت HRBot','title');
            const actions=div(top,undefined,'row');
            cmd(actions,'اجرای ۴ تا ۶','all',true);
            cmd(actions,'پیش‌نمایش','preview');
            button(actions,'تازه‌سازی',()=>refresh(true));
            div(hero,'حساب ' + owner + '  ·  زمان‌ها به وقت تهران  ·  آخرین گزارش ' + date(s.time),'small');
            const eight=div(root,undefined,'box');
            const h=row(eight), e=data.task8;
            div(h,'وظیفهٔ ۸ · اصلاح تایپی و املایی','title');
            button(h,'بازکردن صف ویرایشگر',()=>{
                const tool=window.FaWikiNativeTools;
                if(tool?.version!=='0.5.0'){mw.notify('اسکریپت FaWikiTools نسخهٔ ۰٫۵ را در حساب شخصی نصب کن.');return;}
                tool.open();tool.openBot();
            });
            const editorPhases={done:'پایان یافت',running:'در حال اجرا',paused:'متوقف',cancelled:'لغو شد',failed:'خطا',expired:'منقضی',uncertain:'بررسی تاریخچه لازم است',awaiting:'در انتظار مجوز یا سهمیه',queued:'در صف'};
            div(eight,data.editorVersion!=='0.5.0'?'در انتظار راه‌اندازی پردازشگر':!e?'هنوز فرمانی ثبت نشده است':
                (e.mode==='preview'?'بررسی':'اجرا')+' · '+(editorPhases[e.phase]||e.phase)+' · '+e.results.filter(r=>['checked','saved'].includes(r.state)).length+' از '+e.results.length);
            for(const r of e?.results||[])if(Number.isSafeInteger(r.diff)){
                const a=el('a',eight,'تفاوت '+r.diff+'  ');a.href=mw.util.getUrl('ویژه:تفاوت/'+r.diff);a.target='_blank';a.rel='noopener';
            }
            const metrics=div(hero,undefined,'grid metrics');
            function metric(label,value) {
                const m=div(metrics);
                div(m,label,'small');
                return div(m,value,'value');
            }
            const success=[data.success,data.cycle,data.once].filter(Boolean).sort((a,b)=>seconds(b.end)-seconds(a.end));
            metric('آخرین اجرای موفق',date(success[0]?.end));
            next=data.first && paused.length<3 ? data.first+Math.max(0,Math.floor((now()-data.first)/86400)+1)*86400 : 0;
            metric('نوبت روزانهٔ برنامه‌ریزی‌شده',next?date(next):paused.length===3?'متوقف':'نامشخص');
            countdown=metric('زمان باقی‌مانده','—');
            countdown.dir='ltr';
            countdown.style.textAlign='right';
            clock();
            notice=div(root,pending?'فرمان در صف است. ربات هر دقیقه صف را بررسی می‌کند.':
                job?.phase==='running'?'در حال اجرا · '+describe(job.action):
                daily?.phase==='RUNNING'?'اجرای روزانه در جریان است.':'اجرای دستی زمان‌بندی روزانه را تغییر نمی‌دهد.','notice');
            notice.setAttribute('role','status');
            const grid=div(root,undefined,'grid');
            for (const [k,[name,title,help]] of Object.entries(tasks)) {
                const card=div(grid,undefined,'box card'), head=row(card), off=paused.includes(k);
                div(head,'وظیفهٔ '+number(k),'small');
                div(head,off?'روزانه متوقف':'روزانه فعال','tag');
                link(card,name,title).className='value';
                div(card,help,'small');
                const recent=success.find(x=>x.tasks[k]);
                if (recent) div(card,'آخرین نتیجه · '+number(recent.tasks[k].edits)+' ویرایش · '+date(recent.end),'small');
                const controls=div(card,undefined,'row');
                cmd(controls,'اجرای دستی',k,true);
                cmd(controls,off?'فعال‌سازی روزانه':'توقف روزانه',(off?'resume':'pause')+k);
            }
            const report=div(root,undefined,'box');
            div(report,'گزارش اجرا','value');
            function details(label,result) {
                const group=div(report,undefined,'line');
                div(group,label);
                if (!result?.tasks) return;
                for (const [k,t] of Object.entries(result.tasks)) {
                    const line=div(group,undefined,'row small');
                    div(line,'وظیفهٔ '+number(k)+' · '+number(t.edits??t.planned)+' '+(t.edits===undefined?'تغییر پیشنهادی':'ویرایش')+' · '+number(t.skipped)+' مورد کنارگذاشته‌شده');
                    (t.diffs||[]).forEach((id,i)=>link(line,'تفاوت '+number(i+1),'Special:Diff/'+id));
                }
                if (result.tasks['5'] && result.matched!==undefined)
                    div(group,'درخواست‌های دستی منطبق برای انتقال · '+number(result.matched),'small');
                if (result.revision) link(group,'تفاوت صفحهٔ بحث','Special:Diff/'+result.revision);
                div(group,label.includes('پیش‌نمایش')?'نامزد انتقال · '+number(result.candidates):
                    'انتقال تأییدشده · '+number(result.awards)+' نشان و هدیه، '+number(result.discussions)+' بحث','small');
            }
            const phases={done:'انجام شد',failed:'خطا',interrupted:'قطع شد',running:'در حال اجرا',COMPLETE:'انجام شد',RUNNING:'در حال اجرا',FAILED:'خطا',PAUSED:'متوقف'};
            if (job) details(describe(job.action)+' · '+phases[job.phase]+' · '+date(job.end||job.start)+(job.error?' · '+job.error:''),job.result);
            if (daily) div(report,'آخرین نوبت روزانه · '+date(daily.slot)+' · '+phases[daily.phase],'small');
            if (data.cycle) details('آخرین اجرای روزانهٔ موفق · '+date(data.cycle.end),data.cycle);
            if (data.once) details('آخرین اجرای ترمینال · '+date(data.once.end),data.once);
            if (!job && !daily && !success.length) div(report,'هنوز اجرایی ثبت نشده است.','small');
            if (job?.phase==='failed' || daily?.phase==='FAILED') div(report,'جزئیات خطا را در گزارش Toolforge بررسی کنید.','error');
            const queue=el('details',root,undefined,'box');
            queue.open=!!opened;
            const items=(q?.obj.requests||[]).filter(x=>x.at>now()-604800 && x.at<=now());
            el('summary',queue,'درخواست‌های بایگانی در ۷ روز اخیر · '+number(items.length));
            div(queue,'اعتبار هر درخواست هنگام اجرا با متن فعلی بحث تطبیق داده می‌شود. موارد انجام‌شده نیز تا انقضا در این فهرست می‌مانند.','small');
            const lines=items.map(item=>{
                const line=div(queue,undefined,'row line');
                div(line,date(item.at),'small');
                const receipt=data.receipts?.[item.key];
                if (receipt?.at===item.at) {
                    link(line,'بایگانی تأیید شد · مشاهدهٔ تفاوت','Special:Diff/'+receipt.revision);
                    return null;
                }
                return div(line,item.key.slice(0,12),'small');
            });
            async function matchQueue() {
                if (!queue.open || !items.length || queue.dataset.checked) return;
                queue.dataset.checked='1';
                try {
                    const d=await api.get({...base,prop:'revisions',titles:talk,rvprop:'content',rvslots:'main'});
                    verify(d);
                    const body=d.query.pages[0].revisions[0].slots.main.content.replace(/\r\n/g,'\n');
                    const headings=[...body.matchAll(/^==(?!=)(.+?)(?<![=])==[ \t]*$/gm)];
                    const names=new Map();
                    for (const [i,h] of headings.entries()) {
                        const text=body.slice(h.index,headings[i+1]?.index).trim();
                        const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
                        const key=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('');
                        names.set(key,h[1].trim());
                    }
                    items.forEach((item,i)=>{
                        if (!lines[i]) return;
                        const name=names.get(item.key);
                        const failed=job?.phase==='failed' && ['5','all'].includes(job.action) && item.at<=job.start;
                        lines[i].textContent=name ? (failed?'اجرای آخر ناموفق بود · ':'در انتظار بایگانی · ')+name :
                            'متن تغییر کرده یا از صفحه خارج شده است · انتقال تأیید نشده';
                    });
                } catch (e) { delete queue.dataset.checked; }
            }
            queue.addEventListener('toggle',matchQueue);
            if (opened) matchQueue();
            link(queue,'صفحهٔ بحث و لغو درخواست‌ها',talk);
            if (q) link(queue,' · داده‌های صف',archive);
        }
        async function refresh(force=false) {
            if (busy) return;
            busy=true;
            try {
                const data=await query();
                const key=[data.s.rev,data.r?.rev,data.q?.rev,data.pending].join('/');
                if (force || key!==previous) render(data);
                previous=key;
            } catch(e) {
                previous='';
                root.replaceChildren();
                el('div',root,e.message || 'خطا در خواندن وضعیت ربات.','notice error');
                button(root,'تلاش دوباره',()=>refresh(true));
            } finally { busy=false; }
        }
        await refresh();
        setInterval(clock,1000);
        setInterval(()=>{ if (!document.hidden) refresh(); },20000);
    }
    mw.loader.using(['mediawiki.api','mediawiki.util']).then(init).catch(e=>mw.notify(e.message || 'خطای پنل HRBot',{type:'error'}));
}());

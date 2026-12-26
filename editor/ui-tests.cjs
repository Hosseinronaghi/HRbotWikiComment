'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { parseHTML } = require('linkedom');
const { install } = require('./fawiki-tools.js');
function harness(options = {}) {
    const { window } = parseHTML('<!doctype html><html><head></head><body></body></html>');
    delete window.FaWikiNativeTools; // LinkeDOM exposes unknown window properties through Node globals.
    window.HTMLElement.prototype.scrollIntoView = function () {};
    window.HTMLTextAreaElement.prototype.setSelectionRange = function (a,b) { this.selectionStart = a; this.selectionEnd = b; };
    Object.defineProperty(window.HTMLSelectElement.prototype, 'value', {
        get() { return this.querySelector('option[selected]')?.getAttribute('value') ?? this.querySelector('option')?.getAttribute('value') ?? ''; },
        set(value) { for (const o of this.querySelectorAll('option')) { if (o.getAttribute('value') === value) o.setAttribute('selected', ''); else o.removeAttribute('selected'); } }
    });
    const stored = new Map([['آزمون', { text: 'غلط و غلط. [[شیر|جانور]] <ref>غلط</ref>', revid: 10, ns: 0 }],['آزمون دوم',{text:'متن دوم',revid:20,ns:0}]]), edits = [], ajaxCalls = [];
    const config = { wgDBname: 'fawiki', wgUserName: 'Example', wgUserGroups: ['user'], wgPageName: 'آزمون', wgNamespaceNumber: 0, ...options.config };
    const auth = { rights: options.rights || ["edit"], name: config.wgUserName, groups: config.wgUserGroups };
    const report = { result: [{ type: 1, word: 'غلط', cleaned_word: 'غلط', suggestions: ['درست'] }, { type: 8, word: 'شیر', suggestions: ['شیر (گربه‌سان)|شیر'] }], types: {
        1: { title: 'خطای تایپی', autofix: true, syntax: false }, 8: { title: 'ابهام', autofix: 'D', syntax: false }
    } };
    function snapshot(title) {
        const p = stored.get(title);
        return { curtimestamp: '2026-11-03T10:00:00Z', query: { pages: [p ? { title, ns: p.ns, contentmodel: 'wikitext', protection:p.protection||[], revisions: [{ revid: p.revid, timestamp: '2026-11-03T09:00:00Z', slots: { main: { content: p.text } } }] } : { title, ns: title.startsWith('ویکی‌پدیا:') ? 4 : 0, missing: true }] } };
    }
    const api = {
        get: async p => {
            if(p.meta==='userinfo') return {query:{userinfo:{name:auth.name,groups:auth.groups,rights:auth.rights}}};
            if(p.list) return {query:{[p.list]:[{title:'آزمون'},{title:'آزمون دوم'}]}};
            if(p.prop==='categories') return {query:{pages:[{title:p.titles,categories:options.excludeTitle===p.titles?[{title:'رده:مستثنا'}]:[]}]}};
            if(p.prop==='info|pageprops') return {query:{pages:[{title:p.titles,ns:0,...(options.badDisambiguation?{pageprops:{disambiguation:''}}:{})}]}};
            return snapshot(p.titles);
        },
        post: async () => ({ compare: { body: '<tr><td class="diff-addedline" onclick="alert(1)"><div>تغییر<img src="x" onerror="alert(1)"></div></td></tr>' } }),
        postWithEditToken: async p => {
            edits.push(p); const old = stored.get(p.title);
            const revid = (old?.revid || 0) + 1; stored.set(p.title, { text: p.text, revid, ns: p.title.startsWith('ویکی‌پدیا:') ? 4 : 0 });
            return { edit: { result: 'Success', newrevid: revid, title: p.title } };
        }
    };
    const $ = fn => { if (typeof fn === 'function') fn(); };
    $.ajax = async p => { ajaxCalls.push(p); if (options.serviceError) throw new Error('service unavailable'); return p.url.endsWith('/update') ? 'OK' : report; };
    const mw = { config: { get: k => config[k] }, Api: function () { return api; },
        Title: { newFromText: t => ({ getPrefixedText: () => t, getMainText: () => t.includes(':') ? t.split(':').slice(1).join(':') : t, getFragment: () => '', getNamespaceId: () => t.includes(':') ? 4 : 0 }) },
        util: { addCSS: s => { const style = window.document.createElement('style'); style.textContent = s; window.document.head.append(style); },
            addPortletLink: () => { const a = window.document.createElement('a'); window.document.body.append(a); return a; }, getUrl: t => 'https://fa.wikipedia.org/wiki/' + encodeURIComponent(t) }, loader: { getScript: async () => {} } };
    window.confirm = () => true;
    install(window, mw, $); window.FaWikiNativeTools.open();
    const doc = window.document;
    const button = (label, parent = doc) => { const b = [...parent.querySelectorAll('button')].find(b => b.textContent === label); assert.ok(b, 'button exists: '+label); return b; };
    const click = async (label, parent) => { const b = button(label, parent); await b.onclick(); };
    const field = label => {const l=[...doc.querySelectorAll('label')].find(l=>[...l.childNodes].some(n=>n.nodeType===3 && n.textContent===label));assert.ok(l,'field exists: '+label);return l.querySelector('input,textarea,select');};
    return { window, doc, stored, edits, ajaxCalls, click, button, field, report, auth, api };
}
async function loaded(options) { const h = harness(options); await h.click('دریافت / انتخاب'); await h.click('گزارش اشتباه‌یابِ متن ذخیره‌شده'); return h; }
test('DOM integration: report contexts, selected spelling change, sanitized diff and confirmed save', async () => {
    const h = await loaded(); const rows = h.doc.querySelectorAll('.fwn-issue'); assert.equal(rows.length, 2); assert.equal(rows[0].querySelectorAll('mark').length, 2);
    rows[0].querySelector('select').value = '0'; rows[0].querySelector('input[type=checkbox]').checked = true;
    await h.click('اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس');
    assert.equal(h.doc.querySelector('.fwn-editor').value, 'درست و غلط. [[شیر|جانور]] <ref>غلط</ref>');
    assert.equal(h.edits.length, 0); await h.click('نمایش تفاوت با نسخهٔ مبنا');
    assert.equal(h.doc.querySelector('.fwn-diff img'), null); assert.equal(h.doc.querySelector('.fwn-diff [onclick]'), null);
    const checks = [...h.doc.querySelectorAll('.fwn-confirm input')]; checks.at(-1).checked = true;
    await h.click('ذخیرهٔ همین صفحه در ویکی‌پدیا'); assert.equal(h.edits.length, 1); assert.equal(h.edits[0].assertuser, 'Example');
});
test('DOM integration: selecting two corrections produces one draft before saving', async () => {
    const h = await loaded(); const row = h.doc.querySelector('.fwn-issue'); row.querySelector('select').value = '0';
    const checks = row.querySelectorAll('input[type=checkbox]'); checks[0].checked = true; checks[1].checked = true;
    await h.click('اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس'); assert.ok(h.doc.querySelector('.fwn-editor').value.startsWith('درست و درست.')); assert.equal(h.edits.length, 0);
});
test('DOM integration: missing exception page is previewed and saved with separate confirmation', async () => {
    const h = await loaded(); await h.click('پیش‌نمایش ثبت این واژه فقط برای همین صفحه', h.doc.querySelector('.fwn-issue'));
    const stage = h.doc.querySelector('.fwn-list-stage'); assert.match(stage.textContent, /موارد درست\/آزمون/); assert.equal(h.edits.length, 0);
    stage.querySelector('input[type=checkbox]').checked = true; await h.click('ذخیرهٔ همین تغییر در فهرست', stage);
    assert.equal(h.edits.length, 1); assert.equal(h.edits[0].text, '* غلط\n'); assert.equal(h.edits[0].createonly, true);
});
test('DOM integration: dictionary edit does not trigger refresh until explicitly requested', async () => {
    const h = await loaded(); await h.click('پیش‌نمایش معرفی واژهٔ درست و پرکاربرد به فهرست عمومی', h.doc.querySelector('.fwn-issue'));
    const stage = h.doc.querySelector('.fwn-list-stage'); stage.querySelector('input[type=checkbox]').checked = true; await h.click('ذخیرهٔ همین تغییر در فهرست', stage);
    assert.equal(h.edits[0].title, 'ویکی‌پدیا:اشتباه‌یاب/فهرست موارد درست'); assert.equal(h.ajaxCalls.length, 1);
    await h.click('درخواست به‌روزرسانی فرهنگ سرویس', stage); assert.equal(h.ajaxCalls.length, 2);
});
test('DOM integration: valid disambiguation uses returned pipe-form suggestion and preserves label', async () => {
    const h = await loaded(); const row = h.doc.querySelectorAll('.fwn-issue')[1]; row.querySelector('select').value = '0'; row.querySelector('input[type=checkbox]').checked = true;
    await h.click('اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس'); assert.ok(h.doc.querySelector('.fwn-editor').value.includes('[[شیر (گربه‌سان)|جانور]]')); assert.equal(h.edits.length, 0);
});
test('DOM integration: disambiguation destination validation is atomic', async () => {
    const h = await loaded({ badDisambiguation: true }); const row = h.doc.querySelectorAll('.fwn-issue')[1]; row.querySelector('select').value = '0'; row.querySelector('input[type=checkbox]').checked = true;
    await h.click('اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس'); assert.ok(h.doc.querySelector('.fwn-editor').value.includes('[[شیر|جانور]]')); assert.match(h.doc.querySelector('.fwn-error').textContent, /مقصد/);
});
test('DOM integration: manual editor change clears report and its staged list approval', async () => {
    const h = await loaded(); await h.click('پیش‌نمایش ثبت این واژه فقط برای همین صفحه', h.doc.querySelector('.fwn-issue'));
    const editor = h.doc.querySelector('.fwn-editor'); editor.value += ' تغییر'; editor.oninput();
    assert.equal(h.doc.querySelectorAll('.fwn-issue').length, 0); assert.equal(h.doc.querySelector('.fwn-list-stage'), null); assert.equal(h.edits.length, 0);
});
test('DOM integration: service failure is an error, not a no-issues report', async () => {
    const h = await loaded({ serviceError: true }); assert.match(h.doc.querySelector('.fwn-error').textContent, /service unavailable/); assert.equal(h.doc.querySelectorAll('.fwn-issue').length, 0);
});
async function queued(options={}) {
    const h=harness({config:{wgUserGroups:['autopatrolled']},...options});h.field('فهرست عنوان‌ها؛ هر خط یک عنوان').value='آزمون\nآزمون دوم';await h.click('افزودن فهرست به صف');return h;
}
test('DOM batch: save-and-next saves exactly one reviewed page and loads the next',async()=>{
    const h=await queued();await h.click('شروع / ادامهٔ صف');const e=h.doc.querySelector('.fwn-editor');e.value+=' اصلاح';e.oninput();await h.click('نمایش تفاوت با نسخهٔ مبنا');[...h.doc.querySelectorAll('.fwn-confirm input')].at(-1).checked=true;
    await h.click('ذخیره و بعدی');assert.equal(h.edits.length,1);assert.equal(h.edits[0].title,'آزمون');assert.equal(h.doc.querySelector('.fwn-editor').value,'متن دوم');assert.match(h.doc.querySelector('.fwn-joblog').textContent,/ذخیره‌شده/);
});
test('DOM batch: losing edit permission after review prevents save',async()=>{
    const h=await queued();await h.click('شروع / ادامهٔ صف');const e=h.doc.querySelector('.fwn-editor');e.value+=' اصلاح';e.oninput();await h.click('نمایش تفاوت با نسخهٔ مبنا');[...h.doc.querySelectorAll('.fwn-confirm input')].at(-1).checked=true;
    h.auth.rights=[];await h.click('ذخیره و بعدی');assert.equal(h.edits.length,0);assert.match(h.doc.querySelector('.fwn-error').textContent,/حق ویرایش/);
});
test('DOM batch: unauthorized account cannot gather source titles',async()=>{
    const h=harness({rights:[]});h.field('عنوان یا عبارت جست‌وجو').value='رده:نمونه';await h.click('گردآوری عنوان‌ها');assert.equal(h.field('فهرست عنوان‌ها؛ هر خط یک عنوان').value,'');assert.match(h.doc.querySelector('.fwn-error').textContent,/حق ویرایش/);
});
test('DOM batch: source collection adds titles without loading or editing them',async()=>{
    const h=harness({config:{wgUserGroups:['autopatrolled']}});h.field('عنوان یا عبارت جست‌وجو').value='رده:نمونه';await h.click('گردآوری عنوان‌ها');assert.equal(h.field('فهرست عنوان‌ها؛ هر خط یک عنوان').value,'آزمون\nآزمون دوم');assert.equal(h.doc.querySelector('.fwn-editor').value,'');assert.equal(h.edits.length,0);
});
test('DOM batch: protected and category-excluded pages are skipped with reasons',async()=>{
    const h=await queued({excludeTitle:'آزمون'});h.field('رده‌های مستثنا؛ هر خط یا | یک رده').value='مستثنا';await h.click('شروع / ادامهٔ صف');assert.equal(h.doc.querySelector('.fwn-editor').value,'متن دوم');assert.match(h.doc.querySelector('.fwn-joblog').textContent,/عضویت در رده/);
    const p=await queued();p.stored.get('آزمون').protection=[{type:'edit',level:'sysop'}];await p.click('شروع / ادامهٔ صف');assert.equal(p.doc.querySelector('.fwn-editor').value,'متن دوم');assert.match(p.doc.querySelector('.fwn-joblog').textContent,/حفاظت/);
});
test('DOM batch: enabled literal rule auto-skips unchanged pages and prepares a draft only',async()=>{
    const h=await queued();h.field('آماده‌سازی تغییر همسان هنگام دریافت صفحه').checked=true;h.field('متن جست‌وجو').value='متن';h.field('متن جایگزین').value='نوشته';await h.click('شروع / ادامهٔ صف');assert.equal(h.doc.querySelector('.fwn-editor').value,'نوشته دوم');assert.equal(h.edits.length,0);assert.match(h.doc.querySelector('.fwn-joblog').textContent,/بدون تغییر/);
});
test('DOM batch: stopping an in-flight load discards its result',async()=>{
    const h=await queued();const get=h.api.get;let release,started;const isStarted=new Promise(r=>started=r),wait=new Promise(r=>release=r);
    h.api.get=async p=>{if(p.titles==='آزمون'){started();await wait;}return get(p);};
    const run=h.click('شروع / ادامهٔ صف');await isStarted;h.button('توقف گردآوری / صف').onclick();release();await run;assert.equal(h.doc.querySelector('.fwn-editor').value,'');assert.equal(h.edits.length,0);
});
test('DOM batch: pause during submitted save keeps successful history and does not advance',async()=>{
    const h=await queued();await h.click('شروع / ادامهٔ صف');const e=h.doc.querySelector('.fwn-editor');e.value+=' اصلاح';e.oninput();await h.click('نمایش تفاوت با نسخهٔ مبنا');[...h.doc.querySelectorAll('.fwn-confirm input')].at(-1).checked=true;
    const edit=h.api.postWithEditToken;h.api.postWithEditToken=async p=>{h.button('توقف گردآوری / صف').onclick();return edit(p);};
    await h.click('ذخیره و بعدی');assert.equal(h.edits.length,1);assert.ok(h.doc.querySelector('.fwn-editor').value.startsWith('غلط'));assert.match(h.doc.querySelector('.fwn-joblog').textContent,/ذخیره‌شده/);
});
test('DOM batch: pausing during skip permission check does not restart the queue',async()=>{
    const h=await queued();await h.click('شروع / ادامهٔ صف');const get=h.api.get;let release,started;const wait=new Promise(r=>release=r),isStarted=new Promise(r=>started=r);
    h.api.get=async p=>{if(p.meta==='userinfo'){started();await wait;}return get(p);};
    const run=h.click('رد و بعدی');await isStarted;h.button('توقف گردآوری / صف').onclick();release();await run;assert.ok(h.doc.querySelector('.fwn-editor').value.startsWith('غلط'));assert.doesNotMatch(h.doc.querySelector('.fwn-joblog').textContent,/با تصمیم کاربر/);
});
test('DOM local session restores draft without confirmation and rejects stale revisions',async()=>{
    const a=await queued(), data=new Map();
    const store={setItem:(k,v)=>data.set(k,v),getItem:k=>data.get(k),removeItem:k=>data.delete(k)};
    a.window.localStorage=store;
    await a.click('شروع / ادامهٔ صف'); const e=a.doc.querySelector('.fwn-editor');e.value='متن اصلاح شده';e.oninput();
    await a.click('ذخیرهٔ جلسه در این مرورگر');
    const b=harness();b.window.localStorage=store;await b.click('ادامهٔ جلسهٔ ذخیره‌شده');
    assert.equal(b.doc.querySelector('.fwn-editor').value,e.value);await b.click('ذخیرهٔ همین صفحه در ویکی‌پدیا');assert.equal(b.edits.length,0);
    const c=harness();c.window.localStorage=store;c.stored.get('آزمون').revid++;await c.click('ادامهٔ جلسهٔ ذخیره‌شده');assert.match(c.doc.querySelector('.fwn-error').textContent,/تغییر/);
});
test('DOM operator hands off reviewed spelling changes without editing',async()=>{
    const h=await loaded({config:{wgUserName:'Hosseinronaghi'}}), row=h.doc.querySelector('.fwn-issue');
    row.querySelector('select').value='0';row.querySelector('input[type=checkbox]').checked=true;
    await h.click('اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس');await h.click('افزودن اصلاح بازبینی‌شده برای HRBot');
    assert.ok(h.doc.querySelector('.fwn-error'));await h.click('نمایش تفاوت با نسخهٔ مبنا');
    [...h.doc.querySelectorAll('.fwn-confirm input')].at(-1).checked=true;await h.click('افزودن اصلاح بازبینی‌شده برای HRBot');
    assert.match(h.doc.querySelector('.fwn-status').textContent,/بستهٔ محلی/);assert.equal(h.edits.length,0);
    await h.click('ذخیرهٔ همین صفحه در ویکی‌پدیا');assert.equal(h.edits.length,0);
});

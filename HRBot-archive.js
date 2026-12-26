/* User:Hosseinronaghi/HRBot-archive.js — load via HRBot-archive-loader.js in common.js. */
;(function () {
    'use strict';
    const owner = 'Hosseinronaghi';
    const source = 'بحث کاربر:' + owner;
    const queue = 'کاربر:' + owner + '/HRBot-archive.json';
    const conf = key => mw.config.get(key);
    if (location.hostname !== 'fa.wikipedia.org' || conf('wgUserName') !== owner ||
        conf('wgNamespaceNumber') !== 3 || conf('wgTitle') !== owner ||
        conf('wgAction') !== 'view' || conf('wgDiffNewId') ||
        !conf('wgRevisionId') || conf('wgRevisionId') !== conf('wgCurRevisionId')) return;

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
    mw.loader.using('mediawiki.api').then(function () {
        const api = new mw.Api();
        async function read(title, section) {
            const query = {action:'query', formatversion:2, titles:title,
                prop:'revisions', rvprop:'ids|content|user', rvslots:'main', rvlimit:1};
            if (section) query.rvsection = section;
            const data = await api.get(query);
            const page = data.query.pages[0];
            if (page.title !== title || page.redirect || page.invalid) throw Error('title');
            return page.missing ? null : page.revisions[0];
        }
        async function digest(text) {
            const bytes = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
            return Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2,'0')).join('');
        }
        async function restore(entries) {
            const prior = await read(queue);
            if (!prior || prior.user!==owner) return;
            const state = JSON.parse(prior.slots.main.content);
            const now = Math.floor(Date.now()/1000);
            const active = new Set(state.requests.filter(r=>r.at>now-604800 && r.at<=now).map(r=>r.key));
            if (!active.size) return;
            const {parse} = await api.get({action:'parse',oldid:conf('wgRevisionId'),
                prop:'sections|wikitext',formatversion:2});
            if (parse.title!==source || parse.revid!==conf('wgRevisionId')) return;
            const body = new TextEncoder().encode(parse.wikitext);
            const heads = parse.sections.filter(h=>Number(h.level)<=2 && Number.isInteger(h.byteoffset));
            for (const [i,h] of heads.entries()) {
                const set = entries.get(String(h.index));
                if (!set || Number(h.level)!==2) continue;
                const text = new TextDecoder().decode(body.slice(h.byteoffset,heads[i+1]?.byteoffset));
                const key = await digest(text.replace(/\r\n/g,'\n').trim());
                if (active.has(key)) set(true);
            }
        }
        async function toggle(section, title, set) {
            const rev = await read(source,section);
            if (!rev || rev.revid !== conf('wgRevisionId')) throw Error('stale');
            const text = rev.slots.main.content.replace(/\r\n/g,'\n').trim();
            if (!/^==(?!=)/.test(text)) throw Error('section');
            const key = await digest(text);
            const prior = await read(queue);
            if (prior && prior.user !== owner) throw Error('author');
            const state = prior ? JSON.parse(prior.slots.main.content) : {version:1,requests:[]};
            if (state.version !== 1 || !Array.isArray(state.requests)) throw Error('schema');
            const now = Math.floor(Date.now()/1000);
            const active = state.requests.filter(r => r.at > now-604800);
            const cancel = active.some(r => r.key === key);
            const question = cancel ? 'درخواست بایگانی این بحث لغو شود؟' :
                'این بحث در اجرای بعدی ربات با دسته‌بندی خودکار بایگانی شود؟';
            if (!window.confirm(question + '\n«' + title + '»\n' + text.slice(0,200))) return;
            state.requests = active.filter(r => r.key !== key);
            if (!cancel) state.requests.push({key, at:now});
            const result = await api.postWithToken('csrf', {
                action:'edit', title:queue, assertuser:owner, text:JSON.stringify(state,null,2),
                summary:cancel ? 'لغو درخواست بایگانی بحث' : 'درخواست بایگانی بحث در اجرای بعدی',
                ...(prior ? {baserevid:prior.revid,nocreate:1} : {createonly:1,contentmodel:'json'})
            });
            if (result.edit.result !== 'Success') throw Error('edit');
            set(!cancel);
            mw.notify(cancel ? 'درخواست لغو شد.' : 'درخواست ثبت شد. تغییر متن بحث، درخواست را بی‌اثر می‌کند.');
        }
        mw.hook('wikipage.content').add(function ($content) {
            const entries = new Map();
            $content[0].querySelectorAll('h2').forEach(heading => {
                const group = heading.closest('.mw-heading') || heading;
                const edit = group.querySelector('.mw-editsection a[href*="section="]');
                if (!edit || group.querySelector('.hrbot-archive')) return;
                const params = new URL(edit.href).searchParams;
                const n = params.get('section');
                if (!/^[1-9][0-9]*$/.test(n) || (params.get('title')||'').replace(/_/g,' ') !== source) return;
                const title = heading.textContent.trim();
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'hrbot-archive';
                decorate(button,'archive');
                const label = document.createElement('span');
                button.append(label);
                function set(pending) {
                    label.textContent = pending ? 'در انتظار بایگانی' : 'بایگانی';
                    button.classList.toggle('pending', pending);
                    button.title = pending ? 'برای لغو درخواست کلیک کنید' : 'ثبت درخواست بایگانی در اجرای بعدی';
                    button.setAttribute('aria-pressed',String(pending));
                }
                set(false);
                entries.set(n,set);
                button.addEventListener('click',async event => {
                    event.stopPropagation();
                    entries.delete(n);
                    button.disabled = true;
                    try { await toggle(n,title,set); }
                    catch (e) { mw.notify('ثبت نشد. صفحه را تازه کنید و دوباره امتحان کنید. (' + (e.message || e) + ')',{type:'error'}); }
                    finally { button.disabled = false; }
                });
                edit.closest('.mw-editsection').after(button);
            });
            if (entries.size) restore(entries).catch(()=>mw.notify('وضعیت صف خوانده نشد. هنگام کلیک دوباره بررسی می‌شود.'));
        });
    });
}());

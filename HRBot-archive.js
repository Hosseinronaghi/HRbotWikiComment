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
        async function toggle(section, title, button) {
            const rev = await read(source,section);
            if (!rev || rev.revid !== conf('wgRevisionId')) throw Error('stale');
            const text = rev.slots.main.content.replace(/\r\n/g,'\n').trim();
            if (!/^==(?!=)/.test(text)) throw Error('section');
            const bytes = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
            const key = Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2,'0')).join('');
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
            button.textContent = cancel ? 'بایگانی' : 'لغو بایگانی';
            mw.notify(cancel ? 'درخواست لغو شد.' : 'درخواست ثبت شد. تغییر متن بحث، درخواست را بی‌اثر می‌کند.');
        }
        mw.hook('wikipage.content').add(function ($content) {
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
                button.textContent = 'بایگانی';
                button.title = 'ثبت یا لغو درخواست بایگانی در اجرای بعدی';
                button.style.cssText = 'background:transparent;color:var(--color-progressive,#36c);border:1px solid var(--border-color-subtle,#c8ccd1);border-radius:8px;font-family:inherit;font-size:.85rem;padding:.1em .65em;margin-inline:.6em;cursor:pointer';
                button.addEventListener('click',async event => {
                    event.stopPropagation();
                    button.disabled = true;
                    try { await toggle(n,title,button); }
                    catch (e) { mw.notify('ثبت نشد. صفحه را تازه کنید و دوباره امتحان کنید. (' + (e.message || e) + ')',{type:'error'}); }
                    finally { button.disabled = false; }
                });
                edit.closest('.mw-editsection').after(button);
            });
        });
    });
}());

/* FaWiki Native Tools 0.5.0 | Personal edits enabled, HRBot task 8 preview only | Original integration code: MIT
 * Official Persian tools are loaded from fa.wikipedia.org and retain their own licences.
 * No automatic saves, OAuth secrets, telemetry or third-party proxy.
 */
(function (root, factory) {
    'use strict';
    if (typeof module === 'object' && module.exports) module.exports = factory();
    else {
        var core = factory();
        if (root.mw && root.jQuery) root.mw.loader.using(['mediawiki.api', 'mediawiki.util', 'mediawiki.Title']).then(function () {
            core.install(root, root.mw, root.jQuery);
        }).catch(function (e) { console.error('FaWikiTools', e); });
    }
}(typeof window !== 'undefined' ? window : globalThis, function () {
    'use strict';
    const VERSION = '0.5.0';
    function fail(message) { throw new Error(message); }
    function normalizeCategory(value) {
        value = String(value).normalize('NFC').replace(/_/g, ' ').trim().replace(/^(?:رده|Category)\s*:/i, '').trim();
        if (!value || /[\x00-\x1f\x7f\[\]{}<>|#]/.test(value) || value.length > 240) fail('نام رده نامعتبر است.');
        return value.replace(/ +/g, ' ');
    }
    function categoryKey(value) { value = normalizeCategory(value); return value.charAt(0).toUpperCase() + value.slice(1); }
    // Strict scanner. Ambiguous/unclosed syntax blocks all category mutations.
    function directCategories(text) {
        const found = [], stack = [];
        const tag = /^(?:nowiki|pre|syntaxhighlight|source|math|ref|references|gallery|code|templatedata|includeonly|noinclude|onlyinclude)$/i;
        let i = 0;
        while (i < text.length) {
            const s = text.slice(i);
            if (s.startsWith('<!--')) {
                const end = text.indexOf('-->', i + 4); if (end < 0) fail('توضیح HTML بسته نشده است.'); i = end + 3; continue;
            }
            const open = /^<([a-z][\w-]*)\b[^>]*>/i.exec(s);
            if (open && tag.test(open[1])) {
                if (/\/\s*>$/.test(open[0])) { i += open[0].length; continue; }
                const closing = new RegExp('</' + open[1] + '\\s*>', 'ig'); closing.lastIndex = i + open[0].length;
                const end = closing.exec(text); if (!end) fail('برچسب محافظت‌شده بسته نشده است: ' + open[1]);
                i = closing.lastIndex; continue;
            }
            if (s.startsWith('{{{')) { stack.push(3); i += 3; continue; }
            if (s.startsWith('{{')) { stack.push(2); i += 2; continue; }
            if (stack.length && s.startsWith('}'.repeat(stack[stack.length - 1]))) { i += stack.pop(); continue; }
            if (s.startsWith('[[')) {
                const end = text.indexOf(']]', i + 2); if (end < 0) fail('پیوند ویکی بسته نشده است.');
                const inside = text.slice(i + 2, end);
                if (!stack.length) {
                    const m = /^\s*(?:رده|Category)\s*:\s*([^|\[\]{}<>]+?)(\|[^\[\]{}<>]*)?\s*$/i.exec(inside);
                    if (m) found.push({ start: i, end: end + 2, name: normalizeCategory(m[1]), key: m[2] || '' });
                }
                // Do not skip a link containing template braces: account for their nesting.
                if (/[{}]/.test(inside)) { i += 2; continue; }
                i = end + 2; continue;
            }
            i++;
        }
        if (stack.length) fail('الگو یا پارامتر بسته نشده است؛ عملیات رده متوقف شد.');
        return found;
    }
    function categoryOperation(text, operation, source, target) {
        if (!['add', 'remove', 'replace'].includes(operation)) fail('عملیات ناشناخته است.');
        const cats = directCategories(text);
        const src = operation === 'add' ? null : normalizeCategory(source);
        const dst = operation === 'remove' ? null : normalizeCategory(target);
        if (src && dst && categoryKey(src) === categoryKey(dst)) return text;
        const hasTarget = dst && cats.some(c => categoryKey(c.name) === categoryKey(dst));
        if (operation === 'add') {
            if (hasTarget) return text;
            const link = '[[رده:' + dst + ']]';
            if (cats.length) { const at = cats[cats.length - 1].end; return text.slice(0, at) + '\n' + link + text.slice(at); }
            // Fail closed for control constructs; appending might change transclusion behaviour.
            if (/<\/?(?:noinclude|includeonly|onlyinclude)\b/i.test(text)) fail('افزودن رده به متن دارای برچسب تراگنجانش نیاز به ویرایش دستی دارد.');
            return text + (text.endsWith('\n') ? '' : '\n') + link + '\n';
        }
        const matches = cats.filter(c => categoryKey(c.name) === categoryKey(src));
        // Keep one destination when duplicate source memberships exist; preserve its first sort key.
        let retained = false;
        const changes = matches.map(c => {
            let replacement = '';
            if (dst && !hasTarget && !retained) { replacement = '[[رده:' + dst + c.key + ']]'; retained = true; }
            return { ...c, replacement };
        });
        for (const c of changes.reverse()) text = text.slice(0, c.start) + c.replacement + text.slice(c.end);
        return text;
    }
    function validatePage(data) {
        const p = data.query && data.query.pages && data.query.pages[0];
        if (!p || p.missing || p.invalid) fail('صفحه پیدا نشد.');
        const r = p.revisions && p.revisions[0], slot = r && r.slots && r.slots.main;
        if (p.contentmodel !== 'wikitext' || !slot || typeof slot.content !== 'string') fail('فقط صفحه‌های دارای ویکی‌متن قابل پردازش‌اند.');
        if (p.redirect) fail('صفحه تغییرمسیر است؛ مقصد را جداگانه انتخاب کن.');
        // Limit maintenance edits to articles, own userspace, project, help and draft; UI filters own userspace.
        if (![0, 2, 4, 12, 118].includes(p.ns)) fail('این فضای نام در نسخهٔ آزمایشی پشتیبانی نمی‌شود.');
        return { title: p.title, ns: p.ns, text: slot.content, revid: r.revid, timestamp: r.timestamp, starttimestamp: data.curtimestamp, proposed: slot.content, protection: p.protection || [], status: 'دریافت‌شده' };
    }
    class Session {
        constructor(api, user) { this.api = api; this.user = user; this.page = null; this.review = null; this.uncertain = false; }
        async read(title) {
            return validatePage(await this.api.get({ action: 'query', prop: 'info|revisions', titles: title,
                rvprop: 'ids|timestamp|content', rvslots: 'main', inprop: 'protection', curtimestamp: 1, formatversion: 2 }));
        }
        setPage(page) { this.page = page; this.review = null; this.uncertain = Boolean(page.uncertain); }
        change(text) { this.page.proposed = text; this.review = null; }
        async compare(summary) {
            this.review = null;
            if (this.uncertain) fail('نتیجهٔ ذخیرهٔ قبلی نامشخص است؛ ابتدا صفحه را دوباره دریافت کن.');
            const p = this.page;
            if (!p || p.proposed === p.text) fail('تغییری برای نمایش وجود ندارد.');
            const snapshot = { page: p, text: p.proposed, summary, revid: p.revid };
            const result = await this.api.post({ action: 'compare', ...(p.missing ? { fromtext: '', fromtitle: p.title, fromcontentmodel: 'wikitext' } : { fromrev: p.revid }), totext: snapshot.text,
                totitle: p.title, tocontentmodel: 'wikitext', prop: 'diff', formatversion: 2 });
            if (this.page !== p || p.proposed !== snapshot.text) fail('متن حین مقایسه تغییر کرد؛ دوباره تفاوت را بگیر.');
            if (!result.compare || typeof result.compare.body !== 'string') fail('نمای تفاوت معتبر دریافت نشد.');
            this.review = snapshot; return result.compare.body;
        }
        async save(summary, confirmed) {
            const p = this.page, r = this.review;
            if (!this.user || !confirmed || !r || this.uncertain || r.page !== p || r.text !== p.proposed || r.summary !== summary || r.revid !== p.revid) fail('نمای تفاوت تازه و تأیید همان تغییر لازم است.');
            this.review = null; // consumed once, including network failures
            const writeGuard = this.beforeWrite ? await this.beforeWrite(p) : null;
            const live = await this.read(p.title);
            if (Boolean(live.missing) !== Boolean(p.missing) || live.revid !== p.revid || live.text !== p.text) fail('تعارض ویرایش: صفحه تغییر کرده است؛ آن را دوباره دریافت کن.');
            if (this.page !== p || p.proposed !== r.text) fail('متن تغییر کرده است.');
            if (writeGuard) writeGuard();
            this.uncertain = true; p.uncertain = true;
            let result;
            try {
                result = await this.api.postWithEditToken({ action: 'edit', title: p.title, text: r.text, summary,
                    baserevid: p.revid, basetimestamp: live.timestamp, starttimestamp: live.starttimestamp,
                    ...(p.missing ? { createonly: true } : { nocreate: true }), assert: 'user', assertuser: this.user, maxlag: 5, minor: Boolean(this.editOptions?.minor), watchlist: this.editOptions?.watch ? 'watch' : 'nochange', formatversion: 2 });
            } catch (error) { p.status = 'ذخیره تأیید نشد؛ دریافت دوباره لازم است'; throw error; }
            if (!result.edit || result.edit.result !== 'Success') fail('ذخیره تأیید نشد؛ ابتدا تاریخچه را بررسی و صفحه را دوباره دریافت کن.');
            this.uncertain = false; p.uncertain = false; p.status = 'ذخیره‌شده'; p.missing = false; p.text = r.text; p.revid = result.edit.newrevid || p.revid;
            // Do not reuse stale timestamps after saving.
            return result.edit;
        }
    }
    const EXCEPTIONS_PREFIX = 'ویکی‌پدیا:اشتباه‌یاب/موارد درست/';
    const GLOBAL_WORDS = 'ویکی‌پدیا:اشتباه‌یاب/فهرست موارد درست';
    const letter = c => /[\p{L}\p{M}\p{N}_\u200c]/u.test(c || '');
    function skipComment(text, at) {
        const end = text.indexOf('-->', at + 4); if (end < 0) fail('توضیح HTML بسته نشده است؛ جایگزینی خودکار ممکن نیست.'); return end + 3;
    }
    function htmlToken(text, at) {
        const m = /^<\/?([a-z][\w-]*)\b/i.exec(text.slice(at)); if (!m) return null;
        let quote = '', i = at + m[0].length;
        for (; i < text.length; i++) {
            const c = text[i]; if (quote) { if (c === quote) quote = ''; }
            else if (c === '"' || c === "'") quote = c;
            else if (c === '>') return { name: m[1].toLowerCase(), end: i + 1, closing: text[at + 1] === '/', self: /\/\s*>$/.test(text.slice(at, i + 1)) };
        }
        fail('برچسب HTML بسته نشده است؛ جایگزینی خودکار ممکن نیست.');
    }
    function protectedTagEnd(text, at, token) {
        if (token.self || token.closing) return token.end;
        let depth = 1, i = token.end;
        while (i < text.length) {
            const next = text.indexOf('<', i); if (next < 0) break;
            if (text.startsWith('<!--', next)) { i = skipComment(text, next); continue; }
            const t = htmlToken(text, next); if (!t) { i = next + 1; continue; }
            if (t.name === token.name && !t.self) depth += t.closing ? -1 : 1;
            if (!depth) return t.end; i = t.end;
        }
        fail('برچسب محافظت‌شده بسته نشده است: ' + token.name);
    }
    const PROTECTED_TAGS = /^(?:nowiki|pre|syntaxhighlight|source|math|chem|score|timeline|ref|references|gallery|code|templatedata|includeonly|noinclude|onlyinclude|script|style|kbd|samp)$/;
    function templateEnd(text, at) {
        const stack = [text.startsWith('{{{', at) ? 3 : 2]; let i = at + stack[0];
        while (i < text.length) {
            if (text.startsWith('<!--', i)) { i = skipComment(text, i); continue; }
            if (text[i] === '<') { const t = htmlToken(text, i); if (t) { i = PROTECTED_TAGS.test(t.name) ? protectedTagEnd(text, i, t) : t.end; continue; } }
            if (text.startsWith('{{{', i)) { stack.push(3); i += 3; continue; }
            if (text.startsWith('{{', i)) { stack.push(2); i += 2; continue; }
            if (text.startsWith('}'.repeat(stack[stack.length - 1]), i)) { i += stack.pop(); if (!stack.length) return i; continue; }
            i++;
        }
        fail('الگو یا پارامتر بسته نشده است؛ جایگزینی خودکار ممکن نیست.');
    }
    function linkEnd(text, at) {
        let depth = 1, i = at + 2;
        while (i < text.length) {
            if (text.startsWith('<!--', i)) { i = skipComment(text, i); continue; }
            if (text.startsWith('{{', i)) { i = templateEnd(text, i); continue; }
            if (text.startsWith('[[', i)) { depth++; i += 2; continue; }
            if (text.startsWith(']]', i)) { depth--; i += 2; if (!depth) return i; continue; }
            i++;
        }
        fail('پیوند ویکی بسته نشده است؛ جایگزینی خودکار ممکن نیست.');
    }
    // Conservative editable prose. Complete templates, references, files/categories,
    // URLs, attributes and link destinations are never spelling-replacement ranges.
    function proseMap(text) {
        if (typeof text !== 'string' || text.length > 2000000) fail('اندازهٔ متن برای بررسی جایگزینی مناسب نیست.');
        const ranges = [], links = [];
        function scan(start, end) {
            let plain = start, i = start;
            const flush = at => { if (at > plain) ranges.push({ start: plain, end: at }); };
            while (i < end) {
                let next = null;
                if ((i === 0 || text[i - 1] === '\n') && /[ \t]/.test(text[i])) { const eol = text.indexOf('\n', i); next = eol < 0 ? end : eol; }
                else if (text.startsWith('{|', i)) {
                    let depth = 1, at = i + 2;
                    while (at < end && depth) {
                        if (text.startsWith('<!--', at)) { at = skipComment(text, at); continue; }
                        if (text.startsWith('{{', at)) { at = templateEnd(text, at); continue; }
                        if (text.startsWith('{|', at)) { depth++; at += 2; }
                        else if (text.startsWith('|}', at)) { depth--; at += 2; } else at++;
                    }
                    if (depth) fail('جدول ویکی بسته نشده است؛ جایگزینی خودکار ممکن نیست.'); next = at;
                }
                else if (text.startsWith('<!--', i)) next = skipComment(text, i);
                else if (text.startsWith('{{', i)) next = templateEnd(text, i);
                else if (text.startsWith('[[', i)) {
                    flush(i); const finish = linkEnd(text, i); if (finish > end) fail('ساختار تو در تو مبهم است.');
                    const body = text.slice(i + 2, finish - 2), pipe = body.indexOf('|');
                    const target = (pipe < 0 ? body : body.slice(0, pipe)).trim();
                    // Plain mainspace links only; no nested constructs or namespace/interwiki links.
                    if (target && !/[\[\]{}<>:#\n\r]/.test(target) && !/[\[\]{}<>]/.test(body)) {
                        const label = pipe < 0 ? body : body.slice(pipe + 1);
                        links.push({ start: i, end: finish, target, label });
                        if (pipe >= 0 && !label.includes('|')) scan(i + 3 + pipe, finish - 2);
                    }
                    i = finish; plain = i; continue;
                } else if (text[i] === '<') {
                    const t = htmlToken(text, i); if (t) next = PROTECTED_TAGS.test(t.name) ? protectedTagEnd(text, i, t) : t.end;
                    // Unknown extension/HTML blocks cannot hide technical text from this scanner.
                    if (t && !t.closing && !t.self && !/^(?:b|i|em|strong|span|div|p|small|big|br|hr|sup|sub|u|s|del|ins|blockquote|center|section|poem)$/.test(t.name)) next = protectedTagEnd(text, i, t);
                } else if (text[i] === '[') {
                    const finish = text.indexOf(']', i + 1); if (finish < 0 || finish >= end) fail('کروشه بسته نشده است؛ جایگزینی خودکار ممکن نیست.'); next = finish + 1;
                } else if (/^[\p{L}\p{N}._%+\u200c-]+@[\p{L}\p{N}.-]+\.[\p{L}]{2,}/u.test(text.slice(i, i + 320))) {
                    const email = /^[\p{L}\p{N}._%+\u200c-]+@[\p{L}\p{N}.-]+\.[\p{L}]{2,}/u.exec(text.slice(i, i + 320)); next = i + email[0].length;
                } else if (/^(?:mailto:|www\.)/i.test(text.slice(i))) {
                    const u = /^[^\s<>\[\]{}|]+/.exec(text.slice(i)); next = i + u[0].length;
                } else if (/(?:https?|ftp):\/\//i.test(text.slice(i, i + 8)) || text.startsWith('//', i)) {
                    const u = /^(?:(?:https?|ftp):)?\/\/[^\s<>\[\]{}|]+/i.exec(text.slice(i)); if (u) next = i + u[0].length;
                } else if (text[i] === '&') {
                    const entity = /^&(?:#\d+|#x[0-9a-f]+|[a-z]+);/i.exec(text.slice(i)); if (entity) next = i + entity[0].length;
                }
                if (next !== null) { flush(i); if (next > end) fail('ساختار متن مبهم است.'); i = next; plain = i; }
                else i++;
            }
            flush(end);
        }
        scan(0, text.length); ranges.sort((a, b) => a.start - b.start); return { ranges, links };
    }
    function parseExceptions(text) { return new Set(String(text).split(/\r?\n/).filter(x => x.startsWith('* ')).map(x => x.slice(2).trim()).filter(Boolean)); }
    function plainWord(value, global) {
        if (typeof value !== 'string' || value !== value.trim() || !value || value.length > 120 || !/^[\p{L}\p{M}\u200c -]+$/u.test(value) || /^\u200c|\u200c$/.test(value)) fail('واژه برای ثبت در فهرست معتبر نیست.');
        if (global && /[\u0643\u0649\u064a\u06aa\ufb50-\ufdff\ufe70-\ufeff]/u.test(value)) fail('برای فهرست عمومی، نخست نویسه‌های واژه را با ابرابزار اصلاح کن.');
        return value;
    }
    function appendWords(text, words, global) {
        const known = parseExceptions(text), added = [];
        for (const value of words) { const word = plainWord(value, global); if (!known.has(word)) { known.add(word); added.push(word); } }
        return text + (added.length ? (text && !text.endsWith('\n') ? '\n' : '') + added.map(w => '* ' + w).join('\n') + '\n' : '');
    }
    function normalizeReport(data) {
        if (!data || !Array.isArray(data.result) || !data.types || typeof data.types !== 'object') fail('ساختار پاسخ اشتباه‌یاب معتبر نیست.');
        return data.result.slice(0, 200).map((issue, id) => {
            if (!issue || typeof issue.word !== 'string' || !issue.word || issue.word.length > 300 || !Array.isArray(issue.suggestions)) fail('رکورد نامعتبر در گزارش اشتباه‌یاب.');
            const type = Object.hasOwn(data.types, String(issue.type)) ? data.types[String(issue.type)] : {};
            return { id, code: Number(issue.type), word: issue.word, cleaned: typeof issue.cleaned_word === 'string' ? issue.cleaned_word : issue.word,
                suggestions: issue.suggestions.filter(s => typeof s === 'string' && s.length <= 300).slice(0, 30),
                type: { title: String(type?.title || issue.type || ''), hint: String(type?.hint || ''), autofix: type?.autofix, syntax: Boolean(type?.syntax) } };
        });
    }
    function strippedProjection(text, offset) {
        let result = '', i = 0; const starts = [], ends = [];
        for (const c of text) {
            if (/[\u064b-\u065f\u0670]/u.test(c)) { if (ends.length) ends[ends.length - 1] = offset + i + c.length; }
            else { result += c; for (let j = 0; j < c.length; j++) { starts.push(offset + i + j); ends.push(offset + i + j + 1); } }
            i += c.length;
        }
        return { result, starts, ends };
    }
    function issueOccurrences(text, map, issue) {
        const disambiguation = issue.type.autofix === 'D', found = [];
        if (disambiguation) {
            for (const link of map.links) if (link.target.replace(/_/g, ' ') === issue.word.replace(/_/g, ' ')) found.push({ ...link, old: text.slice(link.start, link.end), kind: 'link' });
        } else {
            const needle = issue.word.replace(/[\u064b-\u065f\u0670]/g, ''); if (!needle) return [];
            for (const range of map.ranges) {
                const p = range.projection || (range.projection = strippedProjection(text.slice(range.start, range.end), range.start));
                let at = 0;
                while ((at = p.result.indexOf(needle, at)) !== -1) {
                    const last = at + needle.length;
                    if (!letter(p.result[at - 1]) && !letter(p.result[last])) {
                        const start = p.starts[at], end = p.ends[last - 1];
                        found.push({ start, end, old: text.slice(start, end), kind: 'text' });
                    }
                    at = last; if (found.length >= 40) break;
                }
                if (found.length >= 40) break;
            }
        }
        return found.slice(0, 40).map(o => ({ ...o, before: text.slice(Math.max(0, o.start - 65), o.start), after: text.slice(o.end, o.end + 65) }));
    }
    function disambiguationTarget(value) {
        if (typeof value !== 'string' || value.split('|').length > 2 || /[\x00-\x1f\x7f\[\]{}<>]/.test(value)) fail('پیشنهاد ابهام‌زدایی نامعتبر است.');
        const target = value.split('|')[0].trim();
        if (!target || /[:#]/.test(target) || target.length > 240 || /\/\//.test(target)) fail('مقصد ابهام‌زدایی باید عنوان یک مقالهٔ مستقل باشد.');
        return target;
    }
    function replacementFor(occurrence, replacement) {
        if (occurrence.kind === 'link') return '[[' + disambiguationTarget(replacement) + '|' + occurrence.label + ']]';
        if (typeof replacement !== 'string' || !replacement.trim() || replacement.length > 300 || /[\x00-\x1f\x7f\[\]{}<>|]/.test(replacement) || /(?:https?:|ftp:|\/\/)/i.test(replacement)) fail('پیشنهاد دارای کد فنی یا نشانی است؛ آن را دستی بررسی کن.');
        return replacement;
    }
    class TypoPlan {
        constructor(page, data, ignored) {
            this.title = page.title; this.revid = page.revid; this.text = page.proposed; this.created = Date.now();
            let map; this.mapError = '';
            try { map = proseMap(this.text); } catch (error) { this.mapError = error.message; }
            let remaining = 1000;
            this.issues = normalizeReport(data).filter(i => !ignored.has(i.word)).map(issue => {
                let occurrences;
                if (map) occurrences = issueOccurrences(this.text, map, issue);
                else {
                    occurrences = []; let at = 0;
                    while ((at = this.text.indexOf(issue.word, at)) !== -1 && occurrences.length < 5) {
                        occurrences.push({ start: at, end: at + issue.word.length, old: issue.word, kind: 'manual', before: this.text.slice(Math.max(0, at - 65), at), after: this.text.slice(at + issue.word.length, at + issue.word.length + 65) }); at += issue.word.length;
                    }
                }
                occurrences = occurrences.slice(0, remaining); remaining -= occurrences.length;
                return { ...issue, occurrences };
            });
        }
        assertPage(page) {
            if (page.title !== this.title || page.revid !== this.revid || page.proposed !== this.text) fail('متن یا صفحه پس از گزارش تغییر کرده است؛ جایگاه‌ها دیگر معتبر نیستند.');
            if (Date.now() - this.created > 10 * 60 * 1000) fail('گزارش بیش از ده دقیقه قدمت دارد؛ دوباره دریافتش کن.');
        }
        apply(page, choices) {
            this.assertPage(page); if (this.mapError) fail('ساختار متن نیازمند اصلاح دستی است.'); if (!choices.length) fail('هیچ موردی انتخاب نشده است.');
            const edits = choices.map(choice => {
                const issue = this.issues.find(i => i.id === choice.issue);
                if (!issue || !issue.type.autofix || issue.type.syntax) fail('این نوع خطا نیازمند اصلاح دستی است.');
                const occurrence = issue.occurrences[choice.occurrence];
                if (!occurrence || !issue.suggestions.includes(choice.replacement)) fail('پیشنهاد یا جایگاه معتبر نیست.');
                return { ...occurrence, replacement: replacementFor(occurrence, choice.replacement) };
            }).sort((a, b) => a.start - b.start);
            for (let i = 0; i < edits.length; i++) {
                if (i && edits[i].start < edits[i - 1].end) fail('دو انتخاب هم‌پوشان‌اند؛ یکی را کنار بگذار.');
                if (page.proposed.slice(edits[i].start, edits[i].end) !== edits[i].old) fail('متن جایگاه تغییر کرده است.');
            }
            let text = page.proposed;
            for (const edit of edits.reverse()) text = text.slice(0, edit.start) + edit.replacement + text.slice(edit.end);
            return text;
        }
    }
    class WordListEdit extends Session {
        constructor(api, user, source, global, groups = []) {
            super(api, user); this.listTitle = global ? GLOBAL_WORDS : EXCEPTIONS_PREFIX + source; this.source = source; this.global = global; this.canBulk = groups.some(g => ['sysop', 'eliminator', 'patroller'].includes(g));
        }
        async read(title) {
            if (title !== this.listTitle) fail('مقصد ثبت واژه نامعتبر است.');
            const data = await this.api.get({ action: 'query', prop: 'info|revisions', titles: title, rvprop: 'ids|timestamp|content', rvslots: 'main', curtimestamp: 1, formatversion: 2 });
            const p = data.query?.pages?.[0];
            if (!p || p.invalid || p.redirect || p.ns !== 4 || p.title.replace(/_/g, ' ') !== title.replace(/_/g, ' ')) fail('صفحهٔ فهرست نامعتبر یا تغییرمسیر است.');
            if (p.missing) return { title: p.title, ns: 4, missing: true, text: '', proposed: '', revid: 0, starttimestamp: data.curtimestamp };
            return validatePage(data);
        }
        async prepare(words) {
            if (!this.user) fail('برای ثبت واژه وارد حساب شو.');
            if (!this.global && words.length > 1 && !this.canBulk) fail('ثبت چند استثنا در یک نوبت فقط برای گروه‌های مجاز ابزار اصلی فعال است.');
            if (this.global && words.length !== 1) fail('ثبت عمومی هر بار فقط برای یک واژه انجام می‌شود.');
            const p = await this.read(this.listTitle); this.setPage(p); this.change(appendWords(p.text, words, this.global));
            return this.page;
        }
    }

    function listTitles(values, limit = 1000) {
        const result = [], seen = new Set();
        for (let t of values) {
            if (typeof t !== 'string') fail('عنوان در فهرست نامعتبر است.');
            t = t.replace(/_/g, ' ').normalize('NFC').trim().replace(/ +/g, ' ');
            if (!t || /[\x00-\x1f\x7f\[\]{}<>|#]/.test(t) || t.length > 255) fail('عنوان در فهرست نامعتبر است.');
            const key = t.charAt(0).toUpperCase() + t.slice(1);
            if (!seen.has(key)) { seen.add(key); result.push(t); }
            if (result.length > limit) fail('فهرست از سقف مجاز بیشتر است.');
        }
        return result;
    }
    class BatchAccess {
        constructor(api, user) { this.api = api; this.user = user; }
        async require() {
            if (!this.user) fail('برای بخش دسته‌ای وارد حساب شو.');
            const info = await this.api.get({ action: 'query', meta: 'userinfo', uiprop: 'groups|rights|blockinfo', assert: 'user', assertuser: this.user, formatversion: 2 });
            const account = info.query?.userinfo;
            if (!account || account.anon || account.temp || account.name !== this.user || account.blockid ||
                !Array.isArray(account.groups) || account.groups.includes('bot') || account.name === 'HRBot' ||
                !Array.isArray(account.rights) || !account.rights.includes('edit')) fail('حساب شخصی یا حق ویرایش تأیید نشد. برای ربات از اجراگر جداگانه استفاده کن.');
            return true;
        }
    }
    class PageCollector {
        constructor(api) { this.api = api; }
        async collect(kind, value, options = {}, cancelled = () => false) {
            const limit = Number(options.limit ?? 200), ns = Number(options.namespace ?? 0);
            if (!Number.isInteger(limit) || limit < 1 || limit > 1000 || ![0, 2, 4, 6, 12, 14, 118].includes(ns)) fail('سقف نتایج یا فضای نام نامعتبر است.');
            value = String(value).trim(); if (!value) fail('عنوان یا عبارت جست‌وجو را وارد کن.');
            let params, key, lim;
            switch (kind) {
            case 'category': params = { list: 'categorymembers', cmtitle: 'رده:' + normalizeCategory(value), cmnamespace: ns }; key = 'categorymembers'; lim = 'cmlimit'; break;
            case 'backlinks': params = { list: 'backlinks', bltitle: listTitles([value])[0], blnamespace: ns, blfilterredir: options.redirects || 'all' }; key = 'backlinks'; lim = 'bllimit'; break;
            case 'embeddedin': params = { list: 'embeddedin', eititle: listTitles([value])[0], einamespace: ns }; key = 'embeddedin'; lim = 'eilimit'; break;
            case 'imageusage': params = { list: 'imageusage', iutitle: listTitles([value])[0], iunamespace: ns }; key = 'imageusage'; lim = 'iulimit'; break;
            case 'prefix': params = { list: 'allpages', apprefix: value, apnamespace: ns }; key = 'allpages'; lim = 'aplimit'; break;
            case 'search': params = { list: 'search', srsearch: value, srnamespace: ns, srprop: '' }; key = 'search'; lim = 'srlimit'; break;
            case 'links': params = { prop: 'links', titles: listTitles([value])[0], plnamespace: ns }; key = 'links'; lim = 'pllimit'; break;
            default: fail('منبع فهرست ناشناخته است.');
            }
            if (options.redirects && !['all', 'redirects', 'nonredirects'].includes(options.redirects)) fail('فیلتر تغییرمسیر نامعتبر است.');
            const titles = [], seen = new Set(), tokens = new Set(); let continuation = {}, requests = 0;
            while (titles.length < limit) {
                if (cancelled()) fail('گردآوری متوقف شد؛ پاسخ دیرهنگام کنار گذاشته شد.');
                if (++requests > 100) fail('تعداد درخواست‌های گردآوری از حد مجاز گذشت.');
                const response = await this.api.get({ action: 'query', ...params, ...continuation, [lim]: Math.min(50, limit - titles.length), formatversion: 2 });
                if (cancelled()) fail('گردآوری متوقف شد؛ پاسخ دیرهنگام کنار گذاشته شد.');
                if (response.error || !response.query) fail('پاسخ منبع فهرست معتبر نیست.');
                let items;
                if (key === 'links') {
                    const pages = response.query.pages; if (!Array.isArray(pages) || pages.some(p => p.missing || p.invalid)) fail('صفحهٔ مبدأ پیوندها موجود نیست.');
                    items = pages.flatMap(p => p.links || []);
                } else items = response.query[key];
                if (!Array.isArray(items)) fail('فهرست نتایج معتبر نیست.');
                let processed = 0;
                for (const item of items) {
                    processed++; const title = listTitles([item.title])[0], id = title.charAt(0).toUpperCase() + title.slice(1);
                    if (!seen.has(id)) { seen.add(id); titles.push(title); }
                    if (titles.length === limit) break;
                }
                if (!response.continue || titles.length === limit) return { titles, limited: Boolean(response.continue) || processed < items.length, requests };
                continuation = response.continue;
                if (Object.keys(continuation).some(k => !/^(?:continue|cmcontinue|blcontinue|eicontinue|iucontinue|apcontinue|sroffset|plcontinue)$/.test(k))) fail('توکن ادامهٔ ناشناخته از API دریافت شد.');
                const token = JSON.stringify(continuation); if (tokens.has(token)) fail('توکن ادامه تکرار شد؛ گردآوری متوقف شد.'); tokens.add(token);
            }
            return { titles, limited: true, requests };
        }
    }
    class WorkQueue {
        constructor() { this.jobs = []; this.current = null; this.generation = 0; }
        add(titles, limit = 1000) {
            const canonical = listTitles([...this.jobs.map(j => j.title), ...titles], limit), known = new Set(this.jobs.map(j => j.title.charAt(0).toUpperCase() + j.title.slice(1)));
            for (const title of canonical) if (!known.has(title.charAt(0).toUpperCase() + title.slice(1))) this.jobs.push({ title, state: 'pending', reason: '' });
        }
        next() { return this.jobs.find(j => j.state === 'ready') || this.jobs.find(j => j.state === 'pending'); }
        finish(job, state, reason = '') {
            if (!this.jobs.includes(job) || !['saved', 'skipped', 'error'].includes(state)) fail('وضعیت صف معتبر نیست.');
            job.state = state; job.reason = String(reason).slice(0, 300); if (this.current === job) this.current = null;
        }
        pause() { this.generation++; }
        counts() { return this.jobs.reduce((a, j) => { a[j.state] = (a[j.state] || 0) + 1; return a; }, { pending: 0, ready: 0, saved: 0, skipped: 0, error: 0 }); }
    }
    function regexTest(text, pattern, createWorker) {
        if (pattern.length > 256 || text.length > 2000000) return Promise.reject(new Error('اندازهٔ عبارت منظم یا متن بیش از حد مجاز است.'));
        return new Promise((resolve, reject) => {
            let worker, timer;
            const finish = (error, value) => { clearTimeout(timer); if (worker) worker.terminate(); error ? reject(error) : resolve(value); };
            try {
                worker = createWorker(); timer = setTimeout(() => finish(new Error('مهلت فیلتر عبارت منظم پایان یافت.')), 400);
                worker.onmessage = e => e.data.error ? finish(new Error(e.data.error)) : finish(null, Boolean(e.data.match));
                worker.onerror = () => finish(new Error('اجرای فیلتر عبارت منظم ناموفق بود.'));
                worker.postMessage({ pattern, text });
            } catch (e) { finish(e); }
        });
    }
    function replaceLiteral(text, find, replacement, scope = 'prose') {
        if (!find || find.length > 1000 || replacement.length > 2000) fail('متن جست‌وجو یا جایگزین نامعتبر است.');
        if (scope === 'all') return text.split(find).join(replacement);
        if (scope !== 'prose') fail('دامنهٔ جایگزینی ناشناخته است.');
        if (replacement !== '') replacementFor({ kind: 'text' }, replacement); const map = proseMap(text); let out = text;
        for (const range of map.ranges.slice().reverse()) out = out.slice(0, range.start) + text.slice(range.start, range.end).split(find).join(replacement) + out.slice(range.end);
        return out;
    }

    function botProposal(page, edits) {
        if (page.ns !== 0 || page.protection.length || !Array.isArray(edits) || !edits.length || edits.length > 20 ||
            /\{\{\s*(?:الگو\s*:\s*|template\s*:\s*)?(?:nobots|bots|بدون[ _‌]*ربات|ربات‌ها|ربات ها|ربات|در حال ویرایش)\s*(?:\||\})/iu.test(page.text))
            fail('صفحه یا تعداد اصلاح‌ها برای ربات مناسب نیست.');
        const map = proseMap(page.text);
        let text = page.text, limit = text.length;
        for (const e of edits.slice().sort((a,b)=>b.start-a.start)) {
            const old = plainWord(e.old, false), value = plainWord(e.value, false);
            if (![1,2].includes(e.code) || !Number.isSafeInteger(e.start) || old === value ||
                ![old,value].every(w=>/^[\p{Script=Arabic}\p{M}\u200c]+$/u.test(w) && /\p{L}/u.test(w)) ||
                map.links.some(l=>e.start>=l.start && e.start<l.end) || e.start + old.length > limit || !issueOccurrences(page.text,map,{word:old,type:{}}).some(o=>o.start===e.start && o.old===old))
                fail('فقط اصلاح املایی یا تایپی تک‌واژه‌ای در نثر مجاز است.');
            text = text.slice(0,e.start) + value + text.slice(e.start + old.length);
            limit = e.start;
        }
        return text;
    }

    function install(win, mw, $) {
        if (mw.config.get('wgDBname') !== 'fawiki' || win.FaWikiNativeTools) return;
        const api = new mw.Api({ ajax: { timeout: 25000 } });
        const groups = mw.config.get('wgUserGroups') || [];
        const user = mw.config.get('wgUserName'), session = new Session(api, user), pages = new Map();
        let proof = null, listEdit = null;
        const candidates = new WeakMap(), botJobs = new Map();
        const reviewSummary = () => summary.value.trim() + ' (نیمه‌خودکار با FaWikiTools)';
        const storageKey = 'fwn:4:fawiki:' + user;
        function download(data, name) {
            const url = win.URL.createObjectURL(new win.Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
            const a=E('a'); a.href=url; a.download=name; a.click(); win.setTimeout(()=>win.URL.revokeObjectURL(url),10000);
        }
        let overlay, editor, currentInfo, status, queue, diff, summary, confirmation, fieldset, busy = false, stopped = false;
        const E = (tag, text, cls) => { const e = win.document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
        const announce = (text, error) => { status.textContent = text; status.className = error ? 'fwn-error' : 'fwn-status'; };
        function errorText(error) { return typeof error === 'string' ? error : (error && error.message) || 'ارتباط یا عملیات ناموفق بود؛ دوباره وضعیت صفحه را بررسی کن.'; }
        function invalidate() { session.review = null; if (confirmation) confirmation.checked = false; if (diff) diff.replaceChildren(); }
        const access = new BatchAccess(api, user), collector = new PageCollector(api), work = new WorkQueue();
        let sourceGeneration = 0, batchControls = null, batchStatus, batchLog;
        session.beforeWrite = async p => { const generation = work.generation; await access.require(); return () => { if (generation !== work.generation) fail('صف متوقف شد؛ ویرایش ارسال نشد.'); }; };
        function pauseBatch() { sourceGeneration++; work.pause(); stopped = true; announce('توقف درخواست شد؛ پاسخ خواندنِ دیرهنگام کنار گذاشته می‌شود. ذخیره‌ای که درخواست آن شروع شده قابل لغو نیست.'); }
        function readFilters() {
            if (!batchControls) return {};
            const categories = batchControls.excludeCats.value.split(/[\n|،]/).map(x => x.trim()).filter(Boolean).map(x => 'رده:' + normalizeCategory(x));
            if (categories.length > 20) fail('حداکثر ۲۰ ردهٔ مستثنا وارد کن.');
            return { protected: batchControls.protected.checked, content: batchControls.excludeText.value, regex: batchControls.regex.checked, categories,
                replace: batchControls.useReplace.checked, find: batchControls.find.value, replacement: batchControls.replacement.value, scope: batchControls.scope.value };
        }
        function makeRegexWorker() {
            if (!win.Worker || !win.URL?.createObjectURL) fail('مرورگر امکان فیلتر عبارت منظم در Worker را فراهم نمی‌کند؛ از فیلتر متن ساده استفاده کن.');
            const code = 'onmessage=function(e){try{postMessage({match:new RegExp(e.data.pattern,"u").test(e.data.text)})}catch(x){postMessage({error:x.message})}}';
            const url = win.URL.createObjectURL(new win.Blob([code], { type: 'text/javascript' }));
            try { const worker = new win.Worker(url), terminate = worker.terminate.bind(worker); worker.terminate = () => { terminate(); win.URL.revokeObjectURL(url); }; return worker; } catch (error) { win.URL.revokeObjectURL(url); throw error; }
        }
        async function exclusion(p, filters) {
            if (filters.protected && p.protection?.some(x => x.type === 'edit')) return 'صفحهٔ حفاظت‌شده';
            if (filters.content && (filters.regex ? await regexTest(p.text, filters.content, makeRegexWorker) : p.text.includes(filters.content))) return 'محتوای مستثنا';
            if (filters.categories.length) {
                const r = await api.get({ action: 'query', titles: p.title, prop: 'categories', clcategories: filters.categories.join('|'), cllimit: 50, formatversion: 2 });
                if (!Array.isArray(r.query?.pages) || r.query.pages[0]?.missing) fail('پاسخ بررسی رده‌های مستثنا معتبر نیست.');
                if (r.query.pages[0]?.categories?.length) return 'عضویت در ردهٔ مستثنا';
            }
            return '';
        }
        function renderBatch() {
            if (!batchStatus) return;
            const c = work.counts(); batchStatus.textContent = 'در انتظار: ' + c.pending + ' | آماده: ' + c.ready + ' | ذخیره‌شده: ' + c.saved + ' | ردشده: ' + c.skipped + ' | خطا: ' + c.error;
            batchLog.replaceChildren();
            for (const j of work.jobs) { const row = E('div', j.title + ' — ' + ({ pending: 'در انتظار', ready: 'آمادهٔ بازبینی', saved: 'ذخیره‌شده', skipped: 'ردشده', error: 'خطا' }[j.state]) + (j.reason ? ' — ' + j.reason : '')); batchLog.append(row); }
        }
        async function queueNext() {
            const generation = work.generation, filters = readFilters();
            await access.require(); if (generation !== work.generation) return;
            // Compile and time-limit a user-authored exclusion regex before changing any job.
            if (filters.content && filters.regex) await regexTest('', filters.content, makeRegexWorker);
            if (filters.replace) replaceLiteral('', filters.find, filters.replacement, filters.scope);
            while (generation === work.generation) {
                const job = work.next(); if (!job) { announce('صف پایان یافت.'); renderBatch(); return; }
                try {
                    let p = pages.get(job.pageTitle || job.title);
                    if (!p) p = await session.read(job.title);
                    if (generation !== work.generation) return;
                    ownPage(p); p.batch = true; job.pageTitle = p.title;
                    const reason = await exclusion(p, filters); if (generation !== work.generation) return;
                    if (reason) { work.finish(job, 'skipped', reason); continue; }
                    if (filters.replace && job.state !== 'ready' && !p.restoredDraft) {
                        if (p.proposed !== p.text) fail('این صفحه پیش‌نویس ذخیره‌نشده دارد؛ تغییر همسان روی آن اعمال نشد.');
                        p.proposed = replaceLiteral(p.text, filters.find, filters.replacement, filters.scope);
                        if (p.proposed === p.text) { work.finish(job, 'skipped', 'بدون تغییر با قاعدهٔ انتخاب‌شده'); continue; }
                    }
                    if (!pages.has(p.title) && pages.size >= 50) fail('۵۰ پیش‌نویس باز است؛ ابتدا خروجی بگیر یا پیش‌نویس‌ها را بررسی کن.');
                    pages.set(p.title, p); job.state = 'ready'; work.current = job; select(p);
                    announce('آمادهٔ بازبینی: ' + p.title + '؛ ذخیره یا رد این صفحه با توست.'); renderBatch(); return;
                } catch (error) {
                    if (generation !== work.generation) return;
                    work.finish(job, 'error', errorText(error)); renderBatch();
                    // Errors stop the run; they are never silently interpreted as safe skips.
                    announce('صف روی خطای «' + job.title + '» متوقف شد: ' + errorText(error), true); return;
                }
            }
        }
        async function skipCurrent() {
            const p = requirePage(), job = work.current, generation = work.generation;
            if (!job || job.pageTitle !== p.title) fail('صفحهٔ جاری، مورد آمادهٔ صف نیست.');
            await access.require(); if (generation !== work.generation) return;
            if (p.proposed !== p.text && !win.confirm('این صفحه رد شود؟ پیش‌نویس ذخیره‌نشدهٔ آن در پنل حفظ می‌شود.')) return;
            work.finish(job, 'skipped', 'با تصمیم کاربر');
            if (p.proposed === p.text) pages.delete(p.title);
            await queueNext();
        }
        async function saveCurrent(next = false) {
            if (!user) fail('برای ذخیره وارد حساب ویکی‌پدیا شو.');
            const p = requirePage(), job = work.current, generation = work.generation;
            if (next && (!job || job.pageTitle !== p.title)) fail('ابتدا یک صفحه از صف را برای بازبینی باز کن.');
            session.editOptions = { minor: batchControls?.minor.checked, watch: batchControls?.watch.checked };
            let out;
            try { out = await session.save(reviewSummary(), confirmation.checked); }
            catch (error) { if (job?.pageTitle === p.title) job.reason = 'ذخیره تأیید نشد؛ پیش از ادامه وضعیت را بررسی کن'; throw error; }
            clearProof(); currentInfo.textContent = p.title + ' | نسخهٔ مبنا ' + p.revid; invalidate();
            if (job?.pageTitle === p.title) work.finish(job, 'saved', 'نسخهٔ ' + (out.newrevid || p.revid));
            announce('ذخیره شد: ' + p.title + ' | نسخهٔ ' + (out.newrevid || p.revid));
            const a = E('a', 'دیدن ویرایش ثبت‌شده', 'fwn-link'); a.href = mw.util.getUrl(p.title, { diff: out.newrevid || p.revid }); a.target = '_blank'; a.rel = 'noopener noreferrer'; status.append(' ', a);
            renderBatch();
            if (next && generation === work.generation) { pages.delete(p.title); await queueNext(); }
        }
        function setupBatch(side, titles) {
            const details = E('details'); details.open = true; details.append(E('summary', 'گردآوری و صف نیمه‌خودکار')); side.append(details);
            details.append(E('p', 'صف شخصی مستقل است. هر ویرایش را بازبینی کن. برای کار گسترده ابتدا مجوز و اجماع را بررسی کن.', 'fwn-note'));
            const kind = input(details, 'منبع گردآوری', 'select');
            for (const [v, l] of [['category','اعضای رده'],['backlinks','پیوندهای ورودی'],['embeddedin','تراگنجانش الگو'],['imageusage','کاربرد پرونده'],['links','پیوندهای خروجی'],['prefix','پیشوند عنوان'],['search','جست‌وجوی ویکی']]) { const o = E('option', l); o.value = v; kind.append(o); }
            const value = input(details, 'عنوان یا عبارت جست‌وجو'), ns = input(details, 'فضای نام نتایج', 'select');
            for (const [v,l] of [[0,'مقاله'],[2,'کاربر'],[4,'ویکی‌پدیا'],[6,'پرونده — فقط گردآوری'],[12,'راهنما'],[14,'رده — فقط گردآوری'],[118,'پیش‌نویس']]) { const o=E('option',l);o.value=String(v);ns.append(o); }
            const redirects = input(details, 'فیلتر تغییرمسیر برای پیوندهای ورودی', 'select');
            for (const [v,l] of [['all','هر دو'],['redirects','فقط تغییرمسیرها'],['nonredirects','بدون تغییرمسیر']]) { const o=E('option',l);o.value=v;redirects.append(o); }
            const limit = input(details, 'سقف گردآوری: ۱ تا ۱۰۰۰'); limit.value = '200';
            button(details, 'گردآوری عنوان‌ها', async () => {
                const generation = sourceGeneration; await access.require(); if (generation !== sourceGeneration) return;
                const result = await collector.collect(kind.value, value.value, { limit: Number(limit.value), namespace: Number(ns.value), redirects: redirects.value }, () => generation !== sourceGeneration);
                const old = titles.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean); titles.value = listTitles([...old,...result.titles]).join('\n');
                announce(result.titles.length + ' عنوان گردآوری شد؛ تعداد درخواست‌ها: ' + result.requests + (result.limited ? '؛ سقف نتیجه اعمال شد.' : '؛ نتایج کامل شد.'));
            });
            button(details, 'حذف عنوان‌های تکراری از فهرست', () => { const old=titles.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean), unique=listTitles(old);titles.value=unique.join('\n');announce((old.length-unique.length)+' عنوان تکراری حذف شد.'); });
            button(details, 'افزودن فهرست به صف', async () => {
                const generation = work.generation; await access.require(); if (generation !== work.generation) return;
                const list = listTitles(titles.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)).map(t => { const title=mw.Title.newFromText(t);if(!title)fail('عنوان نامعتبر است.');return title.getPrefixedText(); });
                work.add(list); renderBatch(); announce('فهرست به صف افزوده شد؛ «شروع / ادامهٔ صف» را بزن.');
            });
            const filters = E('details'); filters.append(E('summary', 'استثناها و تغییر همسان')); details.append(filters);
            function check(parent,label,defaultValue=false) { const l=E('label',label,'fwn-confirm'),e=E('input');e.type='checkbox';e.checked=defaultValue;l.prepend(e);parent.append(l);return e; }
            const protect = check(filters,'کنارگذاشتن صفحه‌های حفاظت‌شده',true), excludeText=input(filters,'کنارگذاشتن صفحهٔ حاوی این متن'), regex=check(filters,'فیلتر بالا عبارت منظم است (اجرای محدود در Worker)'), excludeCats=input(filters,'رده‌های مستثنا؛ هر خط یا | یک رده','textarea');
            const useReplace=check(filters,'آماده‌سازی تغییر همسان هنگام دریافت صفحه'), find=input(filters,'متن جست‌وجو'), replacement=input(filters,'متن جایگزین'), scope=input(filters,'دامنهٔ تغییر همسان','select');
            for (const [v,l] of [['prose','فقط نثر با حفاظت بخش‌های فنی'],['all','سراسر ویکی‌متن؛ نیازمند بازبینی دقیق']]) {const o=E('option',l);o.value=v;scope.append(o);}
            const minor=check(filters,'ثبت ویرایش به‌عنوان جزئی'), watch=check(filters,'افزودن صفحه به پیگیری');
            batchControls={ protected:protect, excludeText, regex, excludeCats, useReplace, find, replacement, scope, minor, watch };
            button(details,'شروع / ادامهٔ صف',queueNext);
            button(details,'بازگرداندن موارد خطادار به صف',async()=>{await access.require();for(const j of work.jobs)if(j.state==='error'){j.state='pending';j.reason='';}renderBatch();announce('موارد خطادار برای بررسی دوباره در صف قرار گرفتند.');});
            button(details,'خالی کردن صف',()=>{if(win.confirm('صف و گزارش آن خالی شود؟ پیش‌نویس‌های باز حفظ می‌شوند.')){work.pause();work.jobs=[];work.current=null;renderBatch();}});
            batchStatus=E('p');batchStatus.setAttribute('aria-live','polite');batchLog=E('div',undefined,'fwn-joblog');details.append(batchStatus,batchLog);renderBatch();
        }
        function ownPage(p) {
            if (p.title.startsWith('ویکی‌پدیا:اشتباه‌یاب/فهرست') || p.title.startsWith(EXCEPTIONS_PREFIX)) fail('فهرست‌های اشتباه‌یاب فقط از مسیر اختصاصی ثبت واژه پردازش می‌شوند؛ اصلاح عمومی روی آن‌ها ممکن نیست.');
            if (p.ns !== 2) return;
            const t = mw.Title.newFromText(p.title), owner = t && t.getMainText().split('/')[0];
            if (!user || owner !== user) fail('در فضای کاربری فقط صفحه‌های خودت قابل ویرایش‌اند.');
        }
        async function run(fn) {
            if (busy) return;
            busy = true; fieldset.disabled = true;
            try { await fn(); } catch (e) { announce(errorText(e), true); }
            finally { busy = false; fieldset.disabled = false; renderQueue(); renderBatch(); }
        }
        function renderQueue() {
            queue.replaceChildren();
            for (const p of pages.values()) {
                const b = E('button', p.title + ' — ' + (p.proposed !== p.text ? 'دارای تغییر' : p.status)); b.type = 'button';
                b.disabled = busy; b.onclick = () => select(p); queue.append(b);
            }
        }
        function select(p) {
            proof = null; listEdit = null;
            session.setPage(p); editor.value = p.proposed; currentInfo.textContent = p.title + ' | نسخهٔ مبنا ' + p.revid; overlay.querySelector('.fwn-typos').replaceChildren(); invalidate(); renderQueue();
            announce(p.title + ' | نسخهٔ ' + p.revid);
        }
        async function load(title, force) {
            const parsed = mw.Title.newFromText(title.trim()); if (!parsed || parsed.getFragment()) fail('عنوان صفحه نامعتبر است.');
            const canonical = parsed.getPrefixedText();
            if (!force && pages.has(canonical)) { select(pages.get(canonical)); return; }
            if (!pages.has(canonical) && pages.size >= 50) fail('صف حداکثر ۵۰ صفحه می‌پذیرد. برای کار بیشتر پنل را در زبانهٔ تازه باز کن.');
            const p = await session.read(canonical); ownPage(p); p.batch = Boolean(pages.get(p.title)?.batch || work.jobs.some(j => (j.pageTitle || j.title) === p.title));
            pages.set(p.title, p); select(p);
        }
        function requirePage() { if (!session.page) fail('ابتدا صفحه‌ای دریافت کن.'); return session.page; }
        function clearProof() { proof = null; listEdit = null; if (overlay) overlay.querySelector('.fwn-typos').replaceChildren(E('p', 'متن تغییر کرد؛ گزارش قبلی برای جایگزینی معتبر نیست.')); }
        function update(text) { clearProof(); session.change(text); editor.value = text; invalidate(); renderQueue(); }
        function button(parent, label, fn) {
            const b = E('button', label, 'cdx-button'); b.type = 'button'; b.onclick = () => run(fn); parent.append(b); return b;
        }
        function input(parent, label, tag) {
            const l = E('label', label), node = E(tag || 'input'); if (!tag) node.type = 'text'; l.append(node); parent.append(l); return node;
        }
        function heading(parent, text) { parent.append(E('h3', text)); }
        function safeDiff(html, container = diff) {
            const doc = new win.DOMParser().parseFromString('<table><tbody>' + html + '</tbody></table>', 'text/html');
            const allowed = new Set(['TABLE', 'TBODY', 'THEAD', 'TR', 'TD', 'TH', 'SPAN', 'DIV', 'INS', 'DEL', 'BR']);
            function copy(node) {
                if (node.nodeType === 3) return win.document.createTextNode(node.textContent);
                if (node.nodeType !== 1 || !allowed.has(node.tagName)) return win.document.createTextNode('');
                const out = E(node.tagName.toLowerCase());
                for (const c of node.classList) if (/^(?:diff|mw-diff)[\w-]*$/.test(c)) out.classList.add(c);
                for (const a of ['colspan', 'rowspan']) if (/^[1-9]\d?$/.test(node.getAttribute(a) || '')) out.setAttribute(a, node.getAttribute(a));
                for (const child of node.childNodes) out.append(copy(child)); return out;
            }
            container.replaceChildren(copy(doc.querySelector('table')));
        }
        async function superTool() {
            const p = requirePage();
            if (p.title.replace(/ /g, '_') !== mw.config.get('wgPageName')) fail('ابرابزار به عنوان صفحه وابسته است. صفحهٔ انتخاب‌شده را باز کن و پنل را همان‌جا اجرا کن.');
            if (![0, 2, 4, 12, 118].includes(p.ns)) fail('این فضای نام برای ابرابزار مجاز نیست.');
            announce('در حال بارگیری موتور رسمی ابرابزار…');
            for (const [globalName, name] of [['persianTools', 'persiantools'], ['persianToolsDictionary', 'dictionary'], ['autoEd', 'autoed'], ['persianWikiTools', 'persianwikitools']]) {
                if (!win[globalName]) await mw.loader.getScript(mw.util.getUrl('مدیاویکی:Gadget-Extra-Editbuttons-' + name + '.js', { action: 'raw', ctype: 'text/javascript' }));
                if (!win[globalName]) fail('بارگیری وابستگی ابرابزار تأیید نشد: ' + name);
            }
            if (typeof win.persianWikiTools.superTool !== 'function') fail('رابط ابرابزار تغییر کرده است.');
            const value = win.persianWikiTools.superTool(p.proposed); if (typeof value !== 'string') fail('خروجی ابرابزار معتبر نیست.');
            update(value); announce('ابرابزار روی متن اجرا شد. تفاوت‌ها را بررسی کن.');
        }
        async function typos() {
            const p = requirePage();
            if (p.proposed !== p.text) fail('سرویس، نسخهٔ ذخیره‌شده را بررسی می‌کند. برای گزارش تازه، تغییرها را ذخیره یا از پیش‌نویس خروجی بگیر و متن اصلی را دریافت کن.');
            if (p.uncertain) fail('ابتدا نتیجهٔ ذخیرهٔ قبلی را بررسی و صفحه را دوباره دریافت کن.');
            clearProof(); announce('در حال دریافت گزارش تازه از اشتباه‌یاب…');
            const before = await session.read(p.title); if (before.revid !== p.revid) fail('صفحه تغییر کرده است؛ دوباره دریافت کن.');
            const data = await $.ajax({ url: 'https://persian-typos.toolforge.org/check/' + encodeURIComponent(p.title.replace(/ /g, '_')), dataType: 'json', timeout: 30000, cache: false, xhrFields: { withCredentials: false } });
            const list = new WordListEdit(api, user, p.title, false, groups);
            const exceptions = await list.read(list.listTitle);
            const after = await session.read(p.title); if (after.revid !== p.revid) fail('صفحه هنگام بررسی تغییر کرد؛ گزارش کنار گذاشته شد.');
            proof = new TypoPlan(p, data, parseExceptions(exceptions.text));
            renderProof(p, data.result.length);
            announce('گزارش اشتباه‌یاب دریافت شد؛ هر جایگزینی را جداگانه انتخاب کن.');
        }
        function renderProof(p, total) {
            const plan = proof, report = overlay.querySelector('.fwn-typos'); report.replaceChildren();
            const metadata = E('p', 'صفحه: ' + p.title + ' | نسخهٔ مبنا: ' + p.revid + ' | دریافت: ' + new Date(plan.created).toLocaleTimeString('fa-IR') + ' | مهلت انتخاب: ۱۰ دقیقه'); report.append(metadata);
            report.append(E('p', 'این نتیجه برای متن ذخیره‌شده است. کش داخلی سرویس ممکن است قدیمی باشد؛ کنترل بازبینی به‌تنهایی تازگی کش سرویس را تضمین نمی‌کند. هر پیشنهاد و زمینه‌اش را بررسی کن.', 'fwn-note'));
            if (total > 200) report.append(E('p', 'فقط ۲۰۰ گزارش اول نمایش داده می‌شود.'));
            if (plan.mapError) report.append(E('p', plan.mapError + ' گزارش نمایش داده می‌شود، اما اصلاح‌ها باید در ویکی‌متن به‌صورت دستی انجام شوند.', 'fwn-error'));
            report.append(E('p', 'حداکثر ۴۰ جایگاه برای هر گزارش و مجموعاً ۱۰۰۰ جایگاه نمایش داده می‌شود. الگوها، جدول‌ها، ارجاع‌ها، پرونده‌ها و نشانی‌ها از جایگزینی نگارشی کنار گذاشته می‌شوند.', 'fwn-note'));
            const picks = [], ignoredPicks = [], staged = E('div', undefined, 'fwn-list-stage');
            function clearListReview() { listEdit = null; staged.replaceChildren(); }
            for (const issue of plan.issues) {
                const row = E('section', undefined, 'fwn-issue'); row.append(E('h4', issue.word + ' — ' + issue.type.title));
                if (issue.type.hint) row.append(E('p', issue.type.hint, 'fwn-note'));
                const actionable = !plan.mapError && issue.type.autofix && !issue.type.syntax && issue.suggestions.length;
                if (!actionable) row.append(E('p', 'این مورد فقط گزارش می‌شود؛ اصلاح خودکار برایش فعال نیست.', 'fwn-note'));
                let selectSuggestion;
                if (actionable) {
                    selectSuggestion = input(row, issue.type.autofix === 'D' ? 'مقصد پیشنهادی پیوند' : 'پیشنهاد جایگزینی', 'select');
                    const empty = E('option', 'پیشنهاد را انتخاب کن'); empty.value = ''; selectSuggestion.append(empty);
                    issue.suggestions.forEach((s, i) => { const option = E('option', s); option.value = String(i); selectSuggestion.append(option); });
                } else if (issue.suggestions.length) row.append(E('p', 'پیشنهادهای سرویس: ' + issue.suggestions.join('، ')));
                if (issue.type.autofix === 'D') row.append(E('p', 'فقط مقصد پیوند انتخاب‌شده تغییر می‌کند و متن نمایشی حفظ می‌شود. مقصد باید مقالهٔ موجود و بدون ابهام باشد.', 'fwn-note'));
                if (!issue.occurrences.length) row.append(E('p', 'جایگاه قابل پردازش پیدا نشد؛ ممکن است عبارت داخل کد محافظت‌شده باشد یا گزارش سرویس قدیمی باشد.'));
                issue.occurrences.forEach((occurrence, index) => {
                    const context = E('div', undefined, 'fwn-context'); context.append(E('span', '…' + occurrence.before), E('mark', occurrence.old), E('span', occurrence.after + '…'));
                    row.append(context);
                    if (actionable && occurrence.kind !== 'manual') {
                        const label = E('label', 'این جایگاه اصلاح شود', 'fwn-confirm'), check = E('input'); check.type = 'checkbox'; label.prepend(check); row.append(label);
                        picks.push({ check, select: selectSuggestion, issue, index });
                    }
                    button(row, 'نمایش این جایگاه در ویکی‌متن', () => {
                        plan.assertPage(requirePage()); editor.focus(); editor.setSelectionRange(occurrence.start, occurrence.end); editor.scrollIntoView({ block: 'center' });
                    });
                });
                // A word is proposed individually. Bulk page exceptions retain the official group restriction.
                try {
                    plainWord(issue.word, false);
                    const label = E('label', 'برای استثناهای همین صفحه انتخاب شود', 'fwn-confirm'), check = E('input'); check.type = 'checkbox'; check.onchange = clearListReview; label.prepend(check); row.append(label);
                    ignoredPicks.push({ check, word: issue.word });
                    button(row, 'پیش‌نمایش ثبت این واژه فقط برای همین صفحه', () => stageWords([issue.word], false));
                } catch (_) { /* A syntax fragment is not a word-list entry. */ }
                try {
                    plainWord(issue.cleaned, true);
                    button(row, 'پیش‌نمایش معرفی واژهٔ درست و پرکاربرد به فهرست عمومی', () => stageWords([issue.cleaned], true));
                } catch (_) { /* Nonstandard glyphs and markup may not enter the global word list. */ }
                report.append(row);
            }
            if (!plan.issues.length) report.append(E('p', 'پس از لحاظ استثناها، سرویس موردی گزارش نکرد.'));
            button(report, 'اعمال جایگزینی‌های انتخاب‌شده روی پیش‌نویس', async () => {
                plan.assertPage(requirePage());
                const choices = picks.filter(p => p.check.checked).map(pick => {
                    if (pick.select.value === '') fail('برای هر جایگاه انتخاب‌شده، پیشنهادش را هم انتخاب کن.');
                    return { issue: pick.issue.id, occurrence: pick.index, replacement: pick.issue.suggestions[Number(pick.select.value)] };
                });
                const text = plan.apply(p, choices); // validate everything before any mutation or target lookup
                const disambiguation = new Set(choices.filter(c => plan.issues.find(i => i.id === c.issue).type.autofix === 'D').map(c => disambiguationTarget(c.replacement)));
                for (const target of disambiguation) {
                    const title = mw.Title.newFromText(target);
                    if (!title || title.getNamespaceId() !== 0 || title.getFragment()) fail('مقصد ابهام‌زدایی نامعتبر است.');
                    const result = await api.get({ action: 'query', titles: title.getPrefixedText(), prop: 'info|pageprops', ppprop: 'disambiguation', formatversion: 2 });
                    const page = result.query?.pages?.[0];
                    if (!page || page.missing || page.invalid || page.redirect || page.ns !== 0 || Object.hasOwn(page.pageprops || {}, 'disambiguation')) fail('مقصد باید مقاله‌ای موجود، غیرتغییرمسیر و غیرابهام‌زدایی باشد.');
                }
                plan.assertPage(requirePage());
                if (text === p.proposed) fail('انتخاب‌ها تغییری در متن ایجاد نمی‌کنند.');
                update(text);
                candidates.set(p, {text, edits: choices.map(c=>{
                    const i=plan.issues.find(i=>i.id===c.issue), o=i.occurrences[c.occurrence];
                    return {start:o.start,old:o.old,value:c.replacement,code:i.code};
                })});
                summary.value = 'اصلاح موارد انتخاب‌شده با اشتباه‌یاب';
                announce(choices.length + ' جایگاه در پیش‌نویس اصلاح شد؛ اکنون نمای تفاوت را بگیر و پس از بازبینی ذخیره کن.');
            });
            button(report, 'پیش‌نمایش استثناهای انتخاب‌شده برای همین صفحه', () => stageWords(Array.from(new Set(ignoredPicks.filter(x => x.check.checked).map(x => x.word))), false));
            button(report, 'دریافت دوبارهٔ گزارش از سرویس', typos);
            report.append(staged);
            async function stageWords(words, global) {
                plan.assertPage(requirePage()); clearListReview(); if (!words.length) fail('واژه‌ای برای ثبت انتخاب نشده است.');
                const edit = new WordListEdit(api, user, p.title, global, groups); edit.beforeWrite = session.beforeWrite;
                const candidate = await edit.prepare(words);
                const editSummary = global ? 'افزودن واژهٔ درست و پرکاربرد به فهرست اشتباه‌یاب' : 'ثبت استثنای انتخاب‌شدهٔ اشتباه‌یاب برای [[' + p.title + ']]';
                const html = await edit.compare(editSummary);
                listEdit = edit;
                staged.append(E('h4', global ? 'ثبت در فرهنگ عمومی' : 'ثبت استثنا برای همین صفحه'), E('p', 'مقصد: ' + candidate.title));
                staged.append(E('p', global ? 'فقط واژهٔ درست و پرکاربرد را به فهرست عمومی معرفی کن. درست‌بودن در یک نام خاص یا همین مقاله، برای ثبت عمومی کافی نیست.' : 'این ثبت فقط گزارش‌های همین صفحه را مستثنا می‌کند و متن مقاله را تغییر نمی‌دهد.'));
                const view = E('div', undefined, 'fwn-diff'); safeDiff(html, view); staged.append(view);
                const label = E('label', 'واژه‌ها، مقصد ثبت و تفاوت بالا را بررسی و تأیید می‌کنم.', 'fwn-confirm'), check = E('input'); check.type = 'checkbox'; label.prepend(check); staged.append(label);
                button(staged, 'ذخیرهٔ همین تغییر در فهرست', async () => {
                    if (listEdit !== edit) fail('پیش‌نمایش فهرست دیگر معتبر نیست.');
                    plan.assertPage(requirePage());
                    const out = await edit.save(editSummary, check.checked);
                    listEdit = null; staged.replaceChildren(E('p', 'ثبت شد: ' + (out.title || candidate.title)));
                    const link = E('a', 'دیدن ویرایش ثبت‌شده'); link.href = mw.util.getUrl(candidate.title, { diff: out.newrevid }); link.target = '_blank'; link.rel = 'noopener noreferrer'; staged.append(link);
                    // No refresh endpoint is called before a successful global dictionary edit.
                    if (global) button(staged, 'درخواست به‌روزرسانی فرهنگ سرویس', async () => {
                        await $.ajax({ url: 'https://persian-typos.toolforge.org/update', dataType: 'text', timeout: 30000, cache: false, xhrFields: { withCredentials: false } });
                        announce('درخواست به‌روزرسانی فرهنگ به سرویس رسید؛ زمان اعمال آن را سرویس تعیین می‌کند.');
                    });
                    announce('واژه در فهرست ذخیره شد. برای بازخوانی استثناها، گزارش تازه بگیر.');
                });
                staged.scrollIntoView({ block: 'nearest' });
            }
        }
        function exportDrafts() {
            const data = { user, version: VERSION, generated: new Date().toISOString(), pages: Array.from(pages.values()), queue: work.jobs };
            const url = win.URL.createObjectURL(new win.Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
            const a = E('a'); a.href = url; a.download = 'fawiki-drafts.json'; a.click(); win.setTimeout(() => win.URL.revokeObjectURL(url), 10000);
            announce('خروجی پیش‌نویس‌ها آماده شد.');
        }
        function close() {
            if (busy) { pauseBatch(); return; }
            overlay.hidden = true; win.document.getElementById('pt-fawiki-native')?.focus();
        }
        function open() {
            if (mw.loader.getState?.('codex-styles') != null) mw.loader.load('codex-styles');
            if (overlay) { overlay.hidden = false; overlay.querySelector('button').focus(); return; }
            mw.util.addCSS(`
.fwn-overlay{position:fixed;inset:2vh 2vw;z-index:1000;background:var(--background-color-base,#fff);color:var(--color-base,#202122);border:1px solid #a2a9b1;border-radius:12px;box-shadow:0 8px 45px #0005;overflow:auto;padding:18px;direction:rtl;font-family:inherit;box-sizing:border-box}
.fwn-overlay[hidden]{display:none}.fwn-overlay *{box-sizing:border-box}.fwn-overlay header{display:flex;justify-content:space-between;gap:12px;align-items:center}.fwn-overlay h2{margin:0;font-size:1.35em}.fwn-overlay h3{margin:16px 0 8px;border:0}.fwn-overlay fieldset{border:0;padding:0;min-width:0}.fwn-overlay label{display:block;margin:8px 0}.fwn-overlay input[type=text],.fwn-overlay textarea,.fwn-overlay select{display:block;width:100%;padding:8px;background:var(--background-color-base,#fff);color:inherit;border:1px solid #a2a9b1;border-radius:5px;font:inherit}.fwn-overlay button,.fwn-overlay a.fwn-link{margin:4px;padding:7px 12px;border:1px solid #a2a9b1;border-radius:5px;background:var(--background-color-interactive,#f8f9fa);color:var(--color-base,#202122);cursor:pointer;font:inherit}.fwn-overlay button:disabled{opacity:.5;cursor:wait}.fwn-overlay button:focus-visible{outline:2px solid #36c}.fwn-overlay textarea{min-height:110px}.fwn-overlay .fwn-editor{height:34vh;direction:rtl;font:14px/1.9 monospace}.fwn-layout{display:grid;grid-template-columns:minmax(190px,25%) 1fr;gap:20px}.fwn-queue{max-height:45vh;overflow:auto}.fwn-joblog{max-height:220px;overflow:auto;font-size:.85em;line-height:1.8;overflow-wrap:anywhere}.fwn-queue button{display:block;width:95%;text-align:right}.fwn-error{color:var(--color-error,#b32424);white-space:pre-wrap}.fwn-status{white-space:pre-wrap}.fwn-diff{max-height:45vh;overflow:auto;direction:ltr;border:1px solid #a2a9b1;margin:10px 0}.fwn-diff table{width:100%;table-layout:fixed;word-break:break-word}.fwn-diff td{white-space:pre-wrap;padding:4px;border:1px solid #c8ccd1}.fwn-diff .diff-addedline{background:#d5fdf4;color:#202122}.fwn-diff .diff-deletedline{background:#fee7e6;color:#202122}.fwn-diff ins{background:#a3d3ff;text-decoration:none}.fwn-diff del{background:#ffc7c7;text-decoration:none}.fwn-overlay .fwn-confirm{display:flex;gap:8px}.fwn-issue{padding:12px;border-bottom:1px solid #c8ccd1}.fwn-context{padding:9px;margin:8px 0;border:1px solid #a2a9b1;border-radius:5px;white-space:pre-wrap;line-height:1.9;overflow-wrap:anywhere}.fwn-context mark{background:#ffe49b;color:#202122}.fwn-list-stage{margin-top:15px;padding:10px;border:2px solid #36c}.fwn-issue h4{margin:5px 0}.fwn-overlay details{margin:10px 0}.fwn-overlay .fwn-note{font-size:.9em;line-height:1.9}@media(max-width:750px){.fwn-layout{display:block}.fwn-overlay{inset:1vh 1vw;padding:12px}.fwn-queue{max-height:150px}}
`);
            mw.util.addCSS(".fwn-layout>*{min-width:0}.fwn-overlay summary{cursor:pointer;font-weight:600}.fwn-overlay .cdx-button{height:auto;white-space:normal;min-height:36px}.fwn-overlay .fwn-primary{background:#36c;color:#fff}.fwn-overlay .fwn-status{border-inline-start:3px solid #36c;padding-inline-start:10px}.fwn-overlay aside{border-inline-end:1px solid #a2a9b1;padding-inline-end:12px}@media(max-width:750px){.fwn-overlay aside{border:0;padding:0}.fwn-overlay .fwn-editor{height:48vh}}");
            overlay = E('section', undefined, 'fwn-overlay'); overlay.setAttribute('role', 'dialog'); overlay.setAttribute('aria-label', 'ابزارهای فارسی ویکی‌فا');
            const header = E('header'); header.append(E('h2', 'ابزارهای فارسی ویکی‌فا — ' + VERSION)); const c = E('button', 'بستن'); c.type = 'button'; c.onclick = close; header.append(c); overlay.append(header);
            overlay.append(E('p', 'حساب: ' + (user || 'وارد نشده‌ای؛ ذخیره غیرفعال است') + ' | هر ذخیره نیازمند بازبینی و تأیید جداگانه است.', 'fwn-note'));
            status = E('p', 'آماده', 'fwn-status'); status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite'); overlay.append(status);
            const stop = E('button', 'توقف گردآوری / صف'); stop.type = 'button'; stop.onclick = pauseBatch; overlay.append(stop);
            fieldset = E('fieldset'); const layout = E('div', undefined, 'fwn-layout'), side = E('aside'), main = E('div'); layout.append(side, main); fieldset.append(layout); overlay.append(fieldset);
            heading(side, 'دریافت صفحه‌ها');
            const title = input(side, 'عنوان صفحه'); title.value = mw.config.get('wgNamespaceNumber') >= 0 ? mw.config.get('wgPageName').replace(/_/g, ' ') : '';
            button(side, 'دریافت / انتخاب', async () => load(title.value));
            button(side, 'دریافت دوبارهٔ صفحهٔ انتخاب‌شده', async () => { const p = requirePage(); if (p.proposed !== p.text && !win.confirm('تغییرهای ذخیره‌نشدهٔ این صفحه کنار گذاشته شود؟')) return; await load(p.title, true); });
            const titles = input(side, 'فهرست عنوان‌ها؛ هر خط یک عنوان', 'textarea');
            setupBatch(side, titles);
            heading(side, 'صف صفحه‌ها'); queue = E('div', undefined, 'fwn-queue'); side.append(queue);
            button(side, 'خروجی پیش‌نویس‌ها (JSON)', exportDrafts);
            const restore = input(side, 'بازیابی خروجی JSON', 'input'); restore.type = 'file'; restore.accept = '.json,application/json';
            restore.onchange = () => run(async () => {
                const f=restore.files[0]; if(!f)return;
                if(f.size>10000000)fail('فایل بیش از ۱۰ مگابایت است.');
                await restoreSession(JSON.parse(await f.text()));
            });
            button(side,'ذخیرهٔ جلسه در این مرورگر',()=>{
                if(!user)fail('ابتدا وارد حساب شو.');
                const settings=Object.fromEntries(Object.entries(batchControls).map(([k,e])=>[k,e.type==='checkbox'?e.checked:e.value]));
                const data={version:VERSION,user,settings,pages:[...pages.values()].filter(p=>p.proposed!==p.text),
                    queue:work.jobs.filter(j=>!['saved','skipped'].includes(j.state)),titles:titles.value};
                win.localStorage.setItem(storageKey,JSON.stringify(data));
                announce('صف ناتمام، تنظیمات و پیش‌نویس‌ها در این مرورگر ذخیره شد. صف محلی ربات جداست.');
            });
            button(side,'ادامهٔ جلسهٔ ذخیره‌شده',async()=>{
                const data=JSON.parse(win.localStorage.getItem(storageKey));
                if(!user || !data || data.user!==user || data.version!==VERSION)fail('جلسهٔ سازگار پیدا نشد.');
                if(work.jobs.length || pages.size || titles.value)fail('برای بازیابی جلسه، ابزار را در زبانهٔ تازه باز کن.');
                await restoreSession(data);
                for(const [k,e] of Object.entries(batchControls)){
                    const v=data.settings?.[k];
                    if(e.type==='checkbox')e.checked=v===true;else if(typeof v==='string')e.value=v;
                }
                titles.value=data.titles||''; announce('جلسه بازیابی شد. پیش از ادامه تنظیمات صف را بررسی کن.');
            });
            button(side,'حذف جلسه از مرورگر',()=>{win.localStorage.removeItem(storageKey);announce('جلسهٔ ذخیره‌شده پاک شد.');});
            async function restoreSession(data) {
                const generation=sourceGeneration;
                if (!Array.isArray(data.pages) || data.pages.length>50 || (data.user && data.user!==user)) fail('خروجی نامعتبر یا متعلق به حساب دیگری است.');
                // Validate every imported entry and read its current revision; no imported tokens/reviews are accepted.
                const importedQueue = Array.isArray(data.queue) ? data.queue : [];
                if (importedQueue.length > 1000) fail('صف واردشده بیش از حد مجاز است.');
                if (data.pages.length > 1 || importedQueue.length || data.pages.some(p => p.batch)) await access.require();
                const queueTitles = listTitles(importedQueue.filter(j=>!['saved','skipped'].includes(j.state)).map(j => j.title));
                const staged = [];
                for (const old of data.pages) {
                    if (typeof old.title !== 'string' || typeof old.text !== 'string' || typeof old.proposed !== 'string') fail('رکورد نامعتبر در خروجی.');
                    const p = await session.read(old.title); if (generation !== sourceGeneration) fail('بازیابی متوقف شد؛ هیچ پیش‌نویسی وارد نشد.'); ownPage(p);
                    if (p.revid !== old.revid || p.text !== old.text) fail('نسخهٔ ' + old.title + ' تغییر کرده؛ بازیابی متوقف شد. متن خروجی را دستی بررسی کن.');
                    p.proposed = old.proposed; p.restoredDraft = old.proposed!==p.text; p.batch = Boolean(old.batch || importedQueue.length || data.pages.length > 1); staged.push(p);
                }
                for (const p of staged) { const exists = pages.get(p.title); if (exists && exists.proposed !== exists.text) fail('پیش‌نویس موجود است: ' + p.title); }
                if (new Set([...pages.keys(), ...staged.map(p => p.title)]).size > 50) fail('صف پس از بازیابی بیش از ۵۰ صفحه می‌شود.');
                if (new Set([...work.jobs.map(j=>j.title),...queueTitles]).size > 1000) fail('صف پس از بازیابی بیش از حد مجاز است.');
                if(generation!==sourceGeneration)fail('بازیابی متوقف شد.');
                for (const p of staged) pages.set(p.title, p);
                work.add(queueTitles);
                if (staged.length) select(staged[0]); announce('پیش‌نویس‌ها بازیابی شدند؛ تأیید قبلی منتقل نشده است.');
            }
            heading(main, 'ویکی‌متن صفحهٔ انتخاب‌شده'); currentInfo = E('p', 'صفحه‌ای انتخاب نشده است.'); main.append(currentInfo); editor = E('textarea', undefined, 'fwn-editor'); editor.setAttribute('aria-label', 'ویکی‌متن'); editor.spellcheck = false; editor.oninput = () => { clearProof(); if (session.page) session.change(editor.value); invalidate(); renderQueue(); }; main.append(editor);
            button(main, 'اجرای ابرابزار رسمی روی همین صفحه', superTool);
            button(main, 'گزارش اشتباه‌یابِ متن ذخیره‌شده', typos);
            button(main, 'بازکردن صفحهٔ انتخاب‌شده', () => { const p = requirePage(); const a = E('a'); a.href = mw.util.getUrl(p.title); a.target = '_blank'; a.rel = 'noopener noreferrer'; a.click(); });
            button(main, 'بازگشت به متن دریافت‌شده', () => { const p = requirePage(); if (win.confirm('تمام تغییرهای ذخیره‌نشدهٔ این صفحه کنار گذاشته شود؟')) update(p.text); });
            const typoDetails = E('details'), typoSummary = E('summary', 'گزارش اشتباه‌یاب'); typoDetails.open = true; typoDetails.append(typoSummary, E('div', undefined, 'fwn-typos')); main.append(typoDetails);
            heading(main, 'مدیریت عضویت مستقیم رده');
            const operation = input(main, 'عملیات', 'select'); for (const [value, label] of [['add', 'افزودن'], ['remove', 'حذف'], ['replace', 'جایگزینی']]) { const o = E('option', label); o.value = value; operation.append(o); }
            const source = input(main, 'ردهٔ مبدأ (برای حذف / جایگزینی)'), target = input(main, 'ردهٔ مقصد (برای افزودن / جایگزینی)');
            button(main, 'اعمال روی متن صفحهٔ انتخاب‌شده', async () => {
                const p = requirePage();
                if (operation.value !== 'remove') {
                    const name = normalizeCategory(target.value), exists = await api.get({ action: 'query', titles: 'رده:' + name, formatversion: 2 });
                    if (!exists.query?.pages?.[0] || exists.query.pages[0].missing || exists.query.pages[0].redirect) fail('ردهٔ مقصد موجود نیست یا تغییرمسیر است.');
                }
                update(categoryOperation(p.proposed, operation.value, source.value, target.value)); announce('عملیات روی پیش‌نویس اعمال شد؛ تفاوت‌ها را بررسی کن.');
            });
            main.append(E('p', 'رده‌های درون الگوها، توضیحات و برچسب‌های محافظت‌شده تغییر نمی‌کنند. تناسب موضوعی رده را خودت بررسی کن.', 'fwn-note'));
            summary = input(main, 'خلاصهٔ ویرایش'); summary.value = 'اصلاح با ابزارهای فارسی ویکی‌فا'; summary.maxLength = 220; summary.oninput = invalidate;
            heading(main, 'بازبینی و ذخیره'); diff = E('div', undefined, 'fwn-diff'); main.append(diff);
            button(main, 'نمایش تفاوت با نسخهٔ مبنا', async () => {
                const p = requirePage(); if (!summary.value.trim()) fail('خلاصهٔ ویرایش را بنویس.');
                confirmation.checked = false; const html = await session.compare(reviewSummary());
                safeDiff(html); announce('تفاوت آماده است: ' + p.title + ' | نسخهٔ مبنا ' + p.revid);
            });
            const confirmLabel = E('label', 'تفاوت‌ها را بررسی کردم و همین تغییر را تأیید می‌کنم.', 'fwn-confirm'); confirmation = E('input'); confirmation.type = 'checkbox'; confirmLabel.prepend(confirmation); main.append(confirmLabel);
            main.append(E('p','ذخیره با حساب شخصی «'+user+'» و فقط برای همین صفحه انجام می‌شود. وظیفهٔ ۸ ربات فقط پیش‌نمایش است.'));
            const saveButton = button(main, 'ذخیرهٔ همین صفحه در ویکی‌پدیا', () => saveCurrent(false));
            button(main, 'ذخیره و بعدی', () => saveCurrent(true));
            button(main, 'رد و بعدی', skipCurrent);
            const bot = E('details'); bot.append(E('summary','صف آنلاین HRBot')); main.append(bot);
            bot.hidden=user!=='Hosseinronaghi';
            const count = E('p','فقط خطاهای تایپی و املایی انتخاب‌شده در مقاله‌ها. وظیفهٔ ۸ فقط پیش‌نمایش است. ربات مقاله را ویرایش نمی‌کند. صف و تاریخچهٔ آن عمومی‌اند.'); bot.append(count);
            button(bot,'افزودن اصلاح بازبینی‌شده برای HRBot',async()=>{
                const p=requirePage(), r=session.review, c=candidates.get(p);
                if (!confirmation.checked || !r || r.page!==p || r.revid!==p.revid || r.summary!==reviewSummary() ||
                    p.uncertain || !c || c.text!==p.proposed || r.text!==c.text || botProposal(p,c.edits)!==c.text)
                    fail('اصلاح‌های اشتباه‌یاب را انتخاب و تفاوت همان نسخه را تأیید کن.');
                await access.require();
                if (user!=='Hosseinronaghi' || session.review!==r || !confirmation.checked || (await session.read(p.title)).revid!==p.revid) fail('ربات‌ران یا نسخهٔ مبنا تأیید نشد.');
                if(c.edits.some(e=>![e.old,e.value].every(w=>/^[\u0600-\u06ff][\u0600-\u06ff\u200c]{0,99}$/u.test(w))))fail('واژه برای اجراگر ربات مناسب نیست.');
                if(botJobs.size>=50 && !botJobs.has(p.title)) fail('هر بسته حداکثر ۵۰ مقاله دارد.');
                botJobs.set(p.title,{title:p.title,revid:p.revid,edits:c.edits});
                invalidate(); drawStaged(); count.textContent='تعداد مقاله‌ها در بستهٔ محلی: '+botJobs.size;
                announce('به بستهٔ محلی افزوده شد. برای پیش‌نمایش «بررسی آنلاین بدون ویرایش مقاله» را بزن. ویرایشی ثبت نشد.');
            });
            const stagedList=E('div',undefined,'fwn-joblog');bot.append(stagedList);
            function drawStaged(){
                stagedList.replaceChildren();
                for(const j of botJobs.values()){
                    const row=E('div',j.title+' · '+j.edits.map(e=>e.old+' ← '+e.value).join('، '));
                    button(row,'حذف از بسته',()=>{botJobs.delete(j.title);drawStaged();count.textContent='تعداد مقاله‌های انتخابی: '+botJobs.size;});
                    stagedList.append(row);
                }
            }
            const requestTitle='کاربر:Hosseinronaghi/صف فرمان ویرایشگر.json', statusTitle='کاربر:HRBot/Panel-status';
            const terminal=['done','cancelled','expired','failed','disabled','uncertain'];
            const labels={queued:'در صف',running:'در حال اجرا',pending:'در انتظار',paused:'متوقف',awaiting:'در انتظار مجوز یا سهمیه',saved:'ذخیره شد',checked:'بررسی شد',failed:'خطا',done:'پایان یافت',expired:'منقضی',cancelled:'لغو شد',uncertain:'نتیجه نامشخص؛ تاریخچه را بررسی کن',writing:'در حال ثبت'};
            const remote=E('div',undefined,'fwn-joblog');remote.setAttribute('aria-live','polite');
            let shown='',shownRev=0,seq=0;
            async function readRemote(){
                const data=await api.get({action:'query',titles:requestTitle+'|'+statusTitle,prop:'info|revisions',rvslots:'main',rvprop:'ids|timestamp|user|userid|content',curtimestamp:1,assert:'user',assertuser:user,formatversion:2});
                function read(title,name,id,model){
                    const p=data.query.pages.find(x=>x.title===title);
                    if(!p||p.invalid||p.redirect)fail('عنوان صف یا گزارش معتبر نیست.');
                    if(p.missing)return null;
                    const r=p.revisions[0];
                    if(p.contentmodel!==model||r.user!==name||r.userid!==id||r.userhidden||r.texthidden)fail('نویسنده یا ساختار صف و گزارش تأیید نشد.');
                    return {rev:r.revid,data:JSON.parse(r.slots.main.content.replace(/^<nowiki>|<\/nowiki>$/g,''))};
                }
                const req=read(requestTitle,user,530840,'json'), status=read(statusTitle,'HRBot',898476,'wikitext')?.data;
                if(req && (req.data.v!=='fwn-5'||!Array.isArray(req.data.jobs)||!req.data.jobs.length))fail('ساختار فرمان قبلی ناشناخته است.');
                const now=Math.floor(Date.parse(data.curtimestamp)/1000);
                if(!Number.isFinite(now))fail('زمان ویکی دریافت نشد.');
                const q=req?.data, report=q && status?.task8?.id===q.id ? status.task8:null;
                const finished=!!q && (terminal.includes(report?.phase)||now-q.at>=7200);
                return {req,q,report,finished,now,ready:status?.editorVersion==='0.5.0'};
            }
            async function refreshRemote(){
                const n=++seq, {q,report,ready,req,finished}=await readRemote();
                if(n!==seq)return;
                shown=q?.id||'';shownRev=req?.rev||0;
                remote.replaceChildren();
                if(!ready)remote.append(E('p','پردازشگر ۰٫۵ هنوز در پنل فعال نیست.'));
                if(!q){remote.append(E('p','هنوز فرمانی ثبت نشده است.'));return;}
                const phase=report?.phase;
                remote.append(E('p',(q.mode==='apply'?'اجرای ربات':'فقط بررسی')+' · '+q.id.slice(0,8)+' · '+
                    (finished&&!terminal.includes(phase)?'منقضی':labels[phase]||'در انتظار ربات')+
                    (!finished&&report?.rev!==req.rev?' · فرمان تازه هنوز خوانده نشده':'') ));
                q.jobs.forEach((job,i)=>{
                    const r=report?.results?.[i], line=E('div',job.title+' — '+(labels[r?.state]||'در انتظار')+(r?.reason?' · '+r.reason:''));
                    if(Number.isSafeInteger(r?.diff)){
                        const a=E('a','تفاوت','fwn-link');a.href=mw.util.getUrl(job.title,{diff:r.diff});a.target='_blank';a.rel='noopener';line.append(a);
                    }
                    remote.append(line);
                });
            }
            async function sendOnline(action){
                if(user!=='Hosseinronaghi')fail('فقط حساب ربات‌ران مجاز است.');
                await access.require();
                const {req,q,finished,ready,now}=await readRemote();
                if(!ready && action==='start')fail('ابتدا نسخهٔ ۰٫۵ پردازشگر پنل را روی Toolforge فعال کن.');
                let body;
                if(action==='start'){
                    if(q&&!finished)fail('فرمان قبلی هنوز تمام نشده است. وضعیت را بررسی کن.');
                    const jobs=[...botJobs.values()];
                    if(!jobs.length)fail('ابتدا اصلاح بازبینی‌شده را به صف اضافه کن.');
                    for(const j of jobs){
                        const p=pages.get(j.title);
                        if(!p||p.uncertain||p.revid!==j.revid||botProposal(p,j.edits)!==p.proposed)fail('پیش‌نویس تغییر کرده است. دوباره بازبینی کن: '+j.title);
                    }
                    const id=Array.from(win.crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
                    body={id,action,mode:'preview',at:now,jobs,v:'fwn-5'};
                }else{
                    if(!q||finished||q.id!==shown||req.rev!==shownRev)fail('فرمان فعال تغییر کرده است. وضعیت را تازه کن.');
                    body={...q,action};
                }
                if(body.mode!=='preview')fail('این نسخه فقط فرمان پیش‌نمایش وظیفهٔ ۸ را می‌پذیرد.');
                const text=JSON.stringify(body);
                if(new TextEncoder().encode(text).length>150000)fail('حجم فرمان بالاست. تعداد مقاله‌ها را کم کن.');
                const intent=action==='start'?'فقط بررسی بدون تغییر مقاله':({cancel:'لغو',pause:'توقف',resume:'ادامه'})[action];
                if(!win.confirm(intent+' · '+body.jobs.length+' مقاله\nعنوان و اصلاح‌های انتخابی در تاریخچهٔ عمومی صف ثبت می‌شوند.\n'+body.jobs.map(j=>j.title).join('\n')))return;
                const result=await api.postWithEditToken({action:'edit',title:requestTitle,text,assert:'user',assertuser:user,watchlist:'nochange',maxlag:5,formatversion:2,
                    summary:'وظیفهٔ ۸ HRBot — '+intent,...(req?{baserevid:req.rev,nocreate:true}:{createonly:true,contentmodel:'json'})});
                if(result.edit?.result!=='Success')fail('ثبت فرمان تأیید نشد. وضعیت را تازه کن.');
                announce('فرمان در ویکی ثبت شد. نتیجهٔ ربات را در وضعیت صف ببین.');
                await refreshRemote();
            }
            button(bot,'بررسی آنلاین بدون ویرایش مقاله',()=>sendOnline('start'));
            button(bot,'تازه‌سازی وضعیت',refreshRemote);
            for(const [action,name] of [['pause','توقف ربات'],['resume','ادامهٔ ربات'],['cancel','لغو فرمان']])
                button(bot,name,()=>sendOnline(action));
            bot.append(remote);
            const reportLink=E('a','پنل HRBot');reportLink.href=mw.util.getUrl('کاربر:Hosseinronaghi/HRBot');reportLink.target='_blank';reportLink.rel='noopener';bot.append(reportLink);
            let timer;
            function monitor(){
                win.clearInterval(timer);
                if(!bot.open||overlay.hidden||user!=='Hosseinronaghi')return;
                const poll=()=>{if(!bot.open||overlay.hidden){win.clearInterval(timer);return;}
                    if(!busy&&!win.document.hidden)refreshRemote().catch(e=>{remote.textContent=errorText(e);});};
                poll();timer=win.setInterval(poll,30000);
            }
            bot.ontoggle=monitor;
            win.FaWikiNativeTools.openBot=()=>{open();bot.open=true;bot.scrollIntoView({block:'center'});monitor();};
            button(bot,'دریافت بستهٔ HRBot',()=>{
                if(!botJobs.size) fail('بسته خالی است.');
                download({schema:'fwn-spelling-1',operator:user,bot:'HRBot',jobs:[...botJobs.values()]},'hrbot-plan.json');
            });
            button(bot,'پاک کردن بستهٔ محلی',()=>{if(win.confirm('بستهٔ ربات پاک شود؟')){botJobs.clear();drawStaged();count.textContent='بسته خالی است.';}});
            saveButton.classList.add("fwn-primary");
            if (!user) saveButton.title = 'ورود به حساب لازم است.';
            overlay.append(E('p', 'نسخهٔ نامزد آزمایش. پیش از بستن زبانه، جلسه را ذخیره کن یا خروجی بگیر. پیش از بستن، اصلاحات ربات را ارسال کن. ابرابزار با کد رسمی و متناسب با صفحهٔ باز اجرا می‌شود. اتصال زنده و ذخیره باید در صفحهٔ تمرین آزمایش شوند.', 'fwn-note'));
            win.document.body.append(overlay); c.focus();
            overlay.addEventListener('keydown', e => {
                if (e.key === 'Escape') { e.stopPropagation(); close(); }
            });
        }
        win.addEventListener('beforeunload', e => { if (busy || botJobs.size || work.jobs.some(j => ['pending','ready','error'].includes(j.state)) || Array.from(pages.values()).some(p => p.proposed !== p.text)) { e.preventDefault(); e.returnValue = ''; } });
        win.FaWikiNativeTools = { version: VERSION, open };
        $(function () {
            const link = mw.util.addPortletLink('p-tb', '#', 'ابزارهای فارسی', 'pt-fawiki-native', 'بازکردن پنل ابزارهای فارسی');
            if (link) link.addEventListener('click', e => { e.preventDefault(); open(); });
            else { const b = E('button', 'ابزارهای فارسی'); b.style.cssText = 'position:fixed;bottom:12px;left:12px;z-index:999'; b.onclick = open; win.document.body.append(b); }
        });
    }
    return { VERSION, botProposal, normalizeCategory, directCategories, categoryOperation, validatePage, Session, proseMap, parseExceptions, appendWords, normalizeReport, issueOccurrences, disambiguationTarget, TypoPlan, WordListEdit, BatchAccess, PageCollector, WorkQueue, listTitles, regexTest, replaceLiteral, install };
}));

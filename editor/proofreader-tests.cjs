'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { TypoPlan, WordListEdit, proseMap, parseExceptions, appendWords, normalizeReport, disambiguationTarget } = require('./fawiki-tools.js');
const serviceFixture = require('./fixtures/service-response.json');
function page(text) { return { title: 'آزمون', revid: 10, text, proposed: text }; }
function report(word = 'غلط', suggestions = ['درست'], type = {}) {
    return { result: [{ type: '1', word, suggestions }], types: { 1: { title: 'تایپی', autofix: true, syntax: false, ...type } } };
}
function choices(plan, replacement = 'درست') { return plan.issues[0].occurrences.map((_, i) => ({ issue: 0, occurrence: i, replacement })); }
function queryResult(text = '', revid = 20, missing = false) {
    return { curtimestamp: '2026-11-03T10:00:00Z', query: { pages: [{ title: 'ویکی‌پدیا:اشتباه‌یاب/موارد درست/آزمون', ns: 4,
        contentmodel: 'wikitext', ...(missing ? { missing: true } : { revisions: [{ revid, timestamp: '2026-11-03T09:00:00Z', slots: { main: { content: text } } }] }) }] } };
}
function listAPI(initial, missing = false) {
    const edits = []; let current = queryResult(initial, 20, missing);
    const api = { get: async () => current, post: async () => ({ compare: { body: '<tr><td>diff</td></tr>' } }), postWithEditToken: async p => { edits.push(p); return { edit: { result: 'Success', newrevid: 21 } }; } };
    return { api, edits, change: x => current = x };
}
test('literal word boundaries prevent substring and ZWNJ suffix changes', () => {
    const p = page('غلط، اغلط غلط‌ها غلط!'); const plan = new TypoPlan(p, report(), new Set());
    assert.equal(plan.issues[0].occurrences.length, 2); assert.equal(plan.apply(p, choices(plan)), 'درست، اغلط غلط‌ها درست!');
});
test('diacritics are matched with exact source offsets', () => {
    const p = page('یک غَلَط و غلط.'); const plan = new TypoPlan(p, report(), new Set());
    assert.equal(plan.issues[0].occurrences[0].old, 'غَلَط'); assert.equal(plan.apply(p, choices(plan)), 'یک درست و درست.');
});
test('templates, nested parameters, refs, files, categories and destinations are protected', () => {
    const p = page('غلط {{x|name=غلط|v={{{غلط|غلط}}}}} <ref name="غلط">غلط</ref> [[File:غلط.jpg|غلط]] [[رده:غلط]] [[غلط|غلط]] [[غلط]] <!-- غلط --> <nowiki>غلط</nowiki>');
    const plan = new TypoPlan(p, report(), new Set()); assert.equal(plan.issues[0].occurrences.length, 2);
    assert.equal(plan.apply(p, choices(plan)), p.text.replace(/^غلط/, 'درست').replace('[[غلط|غلط]]', '[[غلط|درست]]'));
});
test('URLs, external labels, HTML attributes, email and preformatted lines stay intact', () => {
    const p = page('غلط https://example.org/غلط [https://x.test غلط] غلط@example.com mailto:غلط@example.com www.x.test/غلط <span title="غلط > غلط">غلط</span>\n غلط کد\nغلط');
    const plan = new TypoPlan(p, report(), new Set()); assert.equal(plan.issues[0].occurrences.length, 3);
    const out = plan.apply(p, choices(plan)); assert.ok(out.includes('title="غلط > غلط"')); assert.ok(out.includes('غلط@example.com')); assert.ok(out.endsWith('\nدرست'));
});
test('complete nested wiki tables and control blocks stay intact', () => {
    const p = page('غلط\n{| class="غلط"\n| غلط\n{|\n| غلط\n|}\n|}\n<includeonly>غلط</includeonly>\nغلط');
    const plan = new TypoPlan(p, report(), new Set()); assert.equal(plan.issues[0].occurrences.length, 2);
});
test('malformed source remains reportable but never authorizes replacements', () => {
    for (const text of ['غلط {{x', 'غلط <ref>x', 'غلط [[x', 'غلط {|\n|x']) {
        const p = page(text), plan = new TypoPlan(p, report(), new Set()); assert.ok(plan.mapError);
        assert.ok(plan.issues[0].occurrences.length); assert.throws(() => plan.apply(p, choices(plan)), /دستی/);
    }
});
test('server-supplied regex syntax is matched literally, never executed', () => {
    const p = page('غلط (a+)+ و aaaaa'); const plan = new TypoPlan(p, report('(a+)+'), new Set());
    assert.equal(plan.issues[0].occurrences.length, 1); assert.equal(plan.issues[0].occurrences[0].old, '(a+)+');
});
test('only selected occurrences change and dollar strings are literal', () => {
    const p = page('غلط و غلط'), plan = new TypoPlan(p, report('غلط', ['$1']), new Set());
    assert.equal(plan.apply(p, [{ issue: 0, occurrence: 1, replacement: '$1' }]), 'غلط و $1');
});
test('markup-bearing spelling replacements are rejected atomically', () => {
    for (const replacement of ['[[بد]]', '<ref>x</ref>', 'الف|ب', 'https://x.test', 'الف\nب']) {
        const p = page('غلط'), plan = new TypoPlan(p, report('غلط', [replacement]), new Set());
        assert.throws(() => plan.apply(p, choices(plan, replacement))); assert.equal(p.proposed, 'غلط');
    }
});
test('overlap across duplicate issues is rejected before mutating text', () => {
    const data = report(); data.result.push({ type: 1, word: 'غلط', suggestions: ['درست'] });
    const p = page('غلط'), plan = new TypoPlan(p, data, new Set());
    assert.throws(() => plan.apply(p, [{ issue: 0, occurrence: 0, replacement: 'درست' }, { issue: 1, occurrence: 0, replacement: 'درست' }]), /هم‌پوشان/);
    assert.equal(p.proposed, 'غلط');
});
test('changed draft, title, revision and expired report invalidate positions', () => {
    for (const change of [p => p.proposed += 'x', p => p.title = 'دیگر', p => p.revid++]) {
        const p = page('غلط'), plan = new TypoPlan(p, report(), new Set()); change(p); assert.throws(() => plan.apply(p, choices(plan)));
    }
    const p = page('غلط'), plan = new TypoPlan(p, report(), new Set()); plan.created -= 600001; assert.throws(() => plan.apply(p, choices(plan)));
});
test('unknown suggestions, occurrence indices and report-only types cannot authorize an edit', () => {
    const p = page('غلط'), plan = new TypoPlan(p, report(), new Set());
    assert.throws(() => plan.apply(p, [{ issue: 0, occurrence: 0, replacement: 'ساختگی' }]));
    assert.throws(() => plan.apply(p, [{ issue: 0, occurrence: 99, replacement: 'درست' }]));
    for (const type of [{ syntax: true }, { autofix: false }]) { const r = new TypoPlan(p, report('غلط', ['درست'], type), new Set()); assert.throws(() => r.apply(p, choices(r))); }
});
test('disambiguation preserves displayed labels, including unpiped original links', () => {
    const p = page('[[شیر]] و [[شیر|جانور]] و شیر [[پرونده:شیر.jpg]]');
    const plan = new TypoPlan(p, report('شیر', ['شیر (گربه‌سان)|شیر'], { autofix: 'D' }), new Set());
    assert.equal(plan.issues[0].occurrences.length, 2);
    assert.equal(plan.apply(p, choices(plan, 'شیر (گربه‌سان)|شیر')), '[[شیر (گربه‌سان)|شیر]] و [[شیر (گربه‌سان)|جانور]] و شیر [[پرونده:شیر.jpg]]');
    assert.equal(disambiguationTarget('شیر (گربه‌سان)|شیر'), 'شیر (گربه‌سان)');
    for (const x of ['رده:الف', 'File:x.jpg|y', 'الف|ب|ج', 'الف#ب', '[[الف]]']) assert.throws(() => disambiguationTarget(x));
});
test('exceptions use complete bullet entries and preserve existing layout when appending', () => {
    const t = '<!-- یادداشت -->\r\n* الف\r\n* ب\r\n';
    assert.deepEqual([...parseExceptions(t)], ['الف', 'ب']);
    assert.equal(appendWords(t, ['ب', 'ج', 'ج'], false), t + '* ج\n');
    assert.equal(new TypoPlan(page('غلط'), report(), new Set(['غلط'])).issues.length, 0);
});
test('word-list markup/newline injection and nonstandard global characters are blocked', () => {
    for (const x of ['الف\n* ب', '{{بد}}', '[الف]', 'الف|ب', ' الف', '\u200cالف']) assert.throws(() => appendWords('', [x], false));
    assert.throws(() => appendWords('', ['علي'], true));
});
test('missing exception page is created only after preview and confirmation', async () => {
    const { api, edits } = listAPI('', true); const edit = new WordListEdit(api, 'Example', 'آزمون', false);
    await edit.prepare(['درست']); await assert.rejects(edit.save('خلاصه', true)); await edit.compare('خلاصه'); await edit.save('خلاصه', true);
    assert.equal(edits.length, 1); assert.equal(edits[0].createonly, true); assert.equal(edits[0].nocreate, undefined); assert.equal(edits[0].baserevid, 0); assert.equal(edits[0].assertuser, 'Example');
});
test('creation races and existing-list revision conflicts prevent a write', async () => {
    for (const missing of [true, false]) {
        const x = listAPI('', missing), edit = new WordListEdit(x.api, 'Example', 'آزمون', false); await edit.prepare(['درست']); await edit.compare('خلاصه');
        x.change(queryResult('* دیگر\n', 30, false)); await assert.rejects(edit.save('خلاصه', true), /تعارض/); assert.equal(x.edits.length, 0);
    }
});
test('word list operations preserve bulk permissions and target boundaries', async () => {
    const { api } = listAPI('');
    const basic = new WordListEdit(api, 'Example', 'آزمون', false); await assert.rejects(basic.prepare(['الف', 'ب']), /گروه/);
    const patrol = new WordListEdit(api, 'Example', 'آزمون', false, ['patroller']); await patrol.prepare(['الف', 'ب']); assert.equal(patrol.page.proposed, '* الف\n* ب\n');
    const global = new WordListEdit(api, 'Example', 'آزمون', true); await assert.rejects(global.prepare(['الف', 'ب']));
    await assert.rejects(basic.read('مقصد ساختگی'));
});
test('word list rejects redirects and never overwrites a list with guessed content', async () => {
    const { api } = listAPI(''); api.get = async () => { const x = queryResult(); x.query.pages[0].redirect = true; return x; };
    const edit = new WordListEdit(api, 'Example', 'آزمون', false); await assert.rejects(edit.prepare(['الف']));
});
test('actual Toolforge response schema and pipe-form disambiguation are accepted', () => {
    const records = normalizeReport(serviceFixture); assert.equal(records.length, 21); assert.ok(records.some(i => i.type.autofix === 'D'));
    const data = { result: serviceFixture.result.filter(i => i.type === 8 && i.word === 'شیر'), types: serviceFixture.types };
    const p = page('[[شیر]]'), plan = new TypoPlan(p, data, new Set());
    assert.equal(plan.apply(p, [{ issue: 0, occurrence: 0, replacement: 'شیر (گربه‌سان)|شیر' }]), '[[شیر (گربه‌سان)|شیر]]');
});

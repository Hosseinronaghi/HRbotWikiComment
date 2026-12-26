'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { Session, categoryOperation: op, directCategories: cats, validatePage } = require('./fawiki-tools.js');
function response(text = 'متن\n[[رده:قدیم|الف]]', revid = 10, extra = {}) {
    return { curtimestamp: '2026-11-02T12:00:00Z', query: { pages: [{ title: 'آزمون', ns: 0, contentmodel: 'wikitext',
        revisions: [{ revid, timestamp: '2026-11-02T11:00:00Z', slots: { main: { content: text } } }], ...extra }] } };
}
function setup() {
    const calls = [];
    const api = { get: async p => { calls.push(p); return response(); }, post: async p => { calls.push(p); return { compare: { body: '<tr><td>diff</td></tr>' } }; },
        postWithEditToken: async p => { calls.push(p); return { edit: { result: 'Success', newrevid: 11, title: 'آزمون' } }; } };
    const s = new Session(api, 'Example'); s.setPage(validatePage(response())); s.change('متن تازه'); return { s, api, calls };
}
test('protected syntax, escaped category links and template parameters are untouched', () => {
    const t = '{{{p|{{x|[[رده:پنهان]]}}}}}\n<!-- [[رده:نظر]] -->\n<ref name="x">[[رده:ارجاع]]</ref>\n<nowiki>[[رده:نمایشی]]</nowiki>\n[[:رده:پیوند]]\n[[رده:قدیم|الف]]';
    assert.deepEqual(cats(t).map(c => c.name), ['قدیم']);
    const changed = op(t, 'replace', 'قدیم', 'تازه');
    assert.equal(changed, t.replace('[[رده:قدیم|الف]]', '[[رده:تازه|الف]]'));
});
test('duplicate source replacement retains one destination and the first sort key', () => {
    assert.equal(op('[[رده:قدیم|الف]]\n[[رده:قدیم|ب]]', 'replace', 'قدیم', 'تازه'), '[[رده:تازه|الف]]\n');
});
test('existing destination is not duplicated and keeps its sort key', () => {
    assert.equal(op('[[رده:قدیم|الف]]\n[[رده:تازه|ب]]', 'replace', 'قدیم', 'تازه'), '\n[[رده:تازه|ب]]');
});
test('category names preserve case beyond the first letter', () => {
    assert.equal(op('[[Category:ABC]]', 'add', '', 'Abc'), '[[Category:ABC]]\n[[رده:Abc]]');
    assert.equal(op('[[Category:abc]]', 'add', '', 'Abc'), '[[Category:abc]]');
});
test('idempotent category add/remove and unrelated text preservation', () => {
    const t = 'متن\n[[رده:عصر باستان]]\n';
    assert.equal(op(t, 'add', '', 'عصر_باستان'), t);
    assert.equal(op(t, 'remove', 'ناموجود', ''), t);
});
test('unclosed protected syntax fails closed', () => {
    for (const t of ['<!-- x', '{{x|[[رده:قدیم]]', '<nowiki>[[رده:قدیم]]', '[[x']) assert.throws(() => op(t, 'remove', 'قدیم', ''));
});
test('transclusion controls are not changed or appended into', () => {
    assert.throws(() => op('<noinclude>متن</noinclude>', 'add', '', 'تازه'));
    assert.equal(op('<noinclude>[[رده:قدیم]]</noinclude>', 'remove', 'قدیم', ''), '<noinclude>[[رده:قدیم]]</noinclude>');
});
test('invalid category input is rejected', () => { for (const x of ['', 'الف|ب', 'الف\nب', 'الف#ب']) assert.throws(() => op('متن', 'add', '', x)); });
test('missing, redirect, non-wikitext and disallowed namespaces rejected', () => {
    for (const extra of [{ missing: true }, { redirect: true }, { contentmodel: 'javascript' }, { ns: 8 }]) assert.throws(() => validatePage(response('متن', 10, extra)));
});
test('no save before review, no anonymous save, no unchecked save', async () => {
    const { s, calls } = setup(); await assert.rejects(s.save('خلاصه', true)); await s.compare('خلاصه');
    await assert.rejects(s.save('خلاصه', false)); s.user = null; await assert.rejects(s.save('خلاصه', true));
    assert.equal(calls.filter(x => x.action === 'edit').length, 0);
});
test('editing text invalidates review and blocks a write', async () => {
    const { s, calls } = setup(); await s.compare('خلاصه'); s.change('ویرایش جدید'); await assert.rejects(s.save('خلاصه', true));
    assert.equal(calls.filter(x => x.action === 'edit').length, 0);
});
test('changed summary cannot reuse prior review', async () => { const { s } = setup(); await s.compare('الف'); await assert.rejects(s.save('ب', true)); });
test('page switching cannot reuse prior review', async () => { const { s } = setup(); await s.compare('الف'); s.setPage(validatePage(response())); await assert.rejects(s.save('الف', true)); });
test('live revision conflict blocks edit', async () => {
    const { s, api, calls } = setup(); await s.compare('خلاصه'); api.get = async () => response('ویرایش شخص دیگر', 11);
    await assert.rejects(s.save('خلاصه', true), /تعارض/); assert.equal(calls.filter(x => x.action === 'edit').length, 0);
});
test('save includes account assertion, revision and conflict safeguards', async () => {
    const { s, calls } = setup(); await s.compare('خلاصه'); await s.save('خلاصه', true);
    const edit = calls.find(x => x.action === 'edit');
    assert.equal(edit.assertuser, 'Example'); assert.equal(edit.assert, 'user'); assert.equal(edit.baserevid, 10);
    assert.equal(edit.nocreate, true); assert.equal(edit.maxlag, 5); assert.equal(edit.text, 'متن تازه');
    await assert.rejects(s.save('خلاصه', true)); assert.equal(calls.filter(x => x.action === 'edit').length, 1);
});
test('uncertain network outcome cannot be retried even after reselecting page', async () => {
    const { s, api } = setup(); await s.compare('خلاصه'); api.postWithEditToken = async () => { throw Error('timeout'); };
    await assert.rejects(s.save('خلاصه', true)); s.setPage(s.page);
    await assert.rejects(s.compare('خلاصه'), /نامشخص/); await assert.rejects(s.save('خلاصه', true));
});
test('malformed diff response cannot authorize save', async () => { const { s, api } = setup(); api.post = async () => ({}); await assert.rejects(s.compare('خلاصه')); assert.equal(s.review, null); });
test('in-flight text mutation cannot authorize an outdated diff', async () => {
    const { s, api } = setup(); api.post = async () => { s.change('تغییر همزمان'); return { compare: { body: '' } }; };
    await assert.rejects(s.compare('خلاصه')); assert.equal(s.review, null);
});
test('edits following a successful save use fresh preflight timestamps', async () => {
    const { s, api, calls } = setup(); await s.compare('خلاصه'); await s.save('خلاصه', true);
    s.change('مرحله دوم'); api.get = async () => { const r = response('متن تازه', 11); r.query.pages[0].revisions[0].timestamp = '2026-11-02T12:05:00Z'; return r; };
    await s.compare('دوم'); await s.save('دوم', true);
    assert.equal(calls.filter(x => x.action === 'edit').at(-1).basetimestamp, '2026-11-02T12:05:00Z');
});

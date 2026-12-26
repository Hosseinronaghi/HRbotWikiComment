const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const source = fs.readFileSync(__dirname+'/../HRBot-archive.js','utf8');
const owner = 'Hosseinronaghi', title = 'بحث کاربر:'+owner;
const config = {wgUserName:owner,wgNamespaceNumber:3,wgTitle:owner,wgAction:'view',wgRevisionId:9,wgCurRevisionId:9};
const body='== عنوان ==\nمتن\n=== پاسخ ===\nنمونه\n';
let callback, saved, revision=9, notify;
const edit={href:'https://fa.wikipedia.org/w/index.php?title='+encodeURIComponent(title)+'&section=1',closest:()=>({after(){}})};
const group={querySelector:q=>q.includes('editsection')?edit:null};
const node={textContent:'عنوان',closest:()=>group};
const label={};
const button={classList:{add(){},toggle(){}},prepend(){},append(){},setAttribute(){},style:{},addEventListener:(event,fn)=>callback=fn};
class Api {
    async get(q){
        const src=q.titles===title;
        if(src) assert.equal(q.rvsection,'1');
        const page={title:q.titles};
        if(!src&&!saved) page.missing=true;
        else page.revisions=[{user:owner,revid:src?revision:20,slots:{main:{content:src?body:saved}}}];
        return {query:{pages:[page]}};
    }
    async postWithToken(kind,q){
        assert.equal(q.title,'کاربر:'+owner+'/HRBot-archive.json');
        assert.equal(q.assertuser,owner);
        assert.equal(kind,'csrf');
        saved=q.text;
        return {edit:{result:'Success'}};
    }
}
const context={URL,location:{hostname:'fa.wikipedia.org'},crypto:crypto.webcrypto,TextEncoder,
    document:{getElementById:()=>true,createElementNS:()=>button,createElement:tag=>tag==='span'?label:button},window:{confirm:()=>true},
    mw:{Api,config:{get:k=>config[k]},loader:{using:()=>Promise.resolve()},
    hook:()=>({add:fn=>fn([{querySelectorAll:()=>[node]}])}),notify:s=>notify=s}};
(async()=>{
    await vm.runInNewContext(source,context);
    const click=()=>callback({stopPropagation(){}});
    await click();
    assert.equal(label.textContent,'در انتظار بایگانی');
    const [item]=JSON.parse(saved).requests;
    assert.equal(item.key,crypto.createHash('sha256').update(body.trim()).digest('hex'));
    await click();
    assert.equal(JSON.parse(saved).requests.length,0);
    assert.equal(label.textContent,'بایگانی');
    revision++;
    await click();
    assert.match(notify,/stale/);
    callback=null;
    config.wgUserName='Other';
    await vm.runInNewContext(source,context);
    assert.equal(callback,null);
    console.log('Button tests OK');
})().catch(err=>{console.error(err);process.exitCode=1;});

const loaderCode = fs.readFileSync(__dirname+'/../HRBot-archive-loader.js','utf8');
const calls = [];
const options = {wgPageName:title.replace(' ','_'),wgAction:'edit'};
const loaderContext = {window:{},mw:{config:{get:key=>options[key]},loader:{load:url=>calls.push(url)}}};
const loadButton = () => vm.runInNewContext(loaderCode,loaderContext);
loadButton();
options.wgAction = 'view';
options.wgPageName += '/1';
loadButton();
assert.equal(calls.length,0);
options.wgPageName = title.replace(' ','_');
loadButton();
loadButton();
assert.deepEqual(calls,['/w/index.php?title=User:Hosseinronaghi/HRBot-archive.js&action=raw&ctype=text/javascript']);

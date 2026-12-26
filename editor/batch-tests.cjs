'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { Worker } = require('node:worker_threads');
const { BatchAccess, PageCollector, WorkQueue, listTitles, replaceLiteral, regexTest, Session, validatePage } = require('./fawiki-tools.js');
function accessAPI(extra={}) {
    return {get:async p=>{assert.equal(p.meta,'userinfo');return {query:{userinfo:{name:'Example',groups:['user'],rights:['edit'],...extra}}};}};
}
test('personal editing independent of AWB and elevated groups',async()=>{
    await new BatchAccess(accessAPI(),'Example').require();
    await new BatchAccess(accessAPI({groups:['sysop']}),'Example').require();
});
test('identity, block, bot account, malformed data or network failure stops personal mode',async()=>{
    for(const o of [{name:'Other'},{anon:true},{temp:true},{groups:['bot']},{rights:[]},{rights:null},{blockid:1}])
        await assert.rejects(new BatchAccess(accessAPI(o),'Example').require());
    await assert.rejects(new BatchAccess({get:async()=>{throw Error('offline');}},'Example').require());
});
test('revoked edit right is checked on every call',async()=>{
    const rights=['edit'], gate=new BatchAccess(accessAPI({rights}),'Example');await gate.require();rights.pop();await assert.rejects(gate.require());
});
test('collector follows continuation and returns more than fifty unique titles',async()=>{
    const calls=[];const api={get:async p=>{calls.push(p);const start=p.cmcontinue?50:0;return {query:{categorymembers:Array.from({length:50},(_,i)=>({title:'صفحه '+(start+i)}))},...(start===0?{continue:{cmcontinue:'next',continue:'-||'}}:{})};}};
    const r=await new PageCollector(api).collect('category','رده:نمونه',{limit:100});assert.equal(r.titles.length,100);assert.equal(calls.length,2);assert.equal(calls[1].cmcontinue,'next');assert.equal(r.limited,false);
});
test('collector enforces cap, deduplicates and never marks complete duplicates as truncated',async()=>{
    const collector=new PageCollector({get:async()=>({query:{search:[{title:'الف'},{title:'الف'},{title:'ب'}]}})});
    const all=await collector.collect('search','متن',{limit:50});assert.deepEqual(all.titles,['الف','ب']);assert.equal(all.limited,false);
    const limited=await collector.collect('search','متن',{limit:1});assert.deepEqual(limited.titles,['الف']);assert.equal(limited.limited,true);
    await assert.rejects(collector.collect('search','متن',{limit:1001}));
});
test('all collection sources use fixed API parameter mappings and namespace',async()=>{
    const specs=[['category','categorymembers','cmtitle'],['backlinks','backlinks','bltitle'],['embeddedin','embeddedin','eititle'],['imageusage','imageusage','iutitle'],['prefix','allpages','apprefix'],['search','search','srsearch'],['links','links','titles']];
    for(const [kind,key,param] of specs){let request;const collector=new PageCollector({get:async p=>{request=p;return {query:key==='links'?{pages:[{links:[{title:'نتیجه'}]}]}:{[key]:[{title:'نتیجه'}]}};}});const r=await collector.collect(kind,'مبدأ',{namespace:4});assert.equal(request.action,'query');assert.ok(request[param]);assert.deepEqual(r.titles,['نتیجه']);}
});
test('collector discards in-flight late responses when stopped',async()=>{
    let stopped=false;const collector=new PageCollector({get:async()=>{stopped=true;return {query:{search:[{title:'دیرهنگام'}]}};}});
    await assert.rejects(collector.collect('search','الف',{},()=>stopped),/متوقف/);
});
test('collector rejects repeated/unknown continuation and malformed responses',async()=>{
    for(const response of [{query:{search:[]},continue:{continue:'x',sroffset:0}},{query:{search:[]},continue:{action:'edit'}},{error:{code:'bad'}},{query:{search:'bad'}}]) {
        const collector=new PageCollector({get:async()=>response});await assert.rejects(collector.collect('search','الف'));
    }
});
test('queue preserves terminal history, deduplicates titles and tracks progress',()=>{
    const q=new WorkQueue();q.add(['الف','ب','الف']);const a=q.next();a.state='ready';q.current=a;q.finish(a,'saved','نسخه ۲');q.add(['الف','ج']);assert.equal(q.jobs.length,3);assert.equal(q.next().title,'ب');assert.equal(q.counts().saved,1);q.pause();assert.equal(q.generation,1);
    assert.throws(()=>q.add(['د'],3));assert.deepEqual(listTitles(['Foo_bar','Foo bar']),['Foo bar']);
});
test('literal replacement defaults to protected prose and dollar text is literal',()=>{
    const text='غلط {{x|غلط}} [[غلط|غلط]] <ref>غلط</ref>';
    assert.equal(replaceLiteral(text,'غلط','$1'),'$1 {{x|غلط}} [[غلط|$1]] <ref>غلط</ref>');
    assert.equal(replaceLiteral(text,'غلط','درست','all'),'درست {{x|درست}} [[درست|درست]] <ref>درست</ref>');
    assert.throws(()=>replaceLiteral(text,'','درست'));assert.throws(()=>replaceLiteral(text,'غلط','{{کد}}'));assert.equal(replaceLiteral('x','x','','all'),'');assert.equal(replaceLiteral('غلط {{x|غلط}}','غلط',''),' {{x|غلط}}');
});
function workerFactory(){const worker=new Worker(`const {parentPort}=require('node:worker_threads');parentPort.on('message',d=>{try{parentPort.postMessage({match:new RegExp(d.pattern,'u').test(d.text)})}catch(e){parentPort.postMessage({error:e.message})}})`,{eval:true});return {postMessage:d=>worker.postMessage(d),terminate:()=>worker.terminate(),set onmessage(fn){worker.on('message',data=>fn({data}));},set onerror(fn){worker.on('error',fn);}};}
test('regex exclusion matches or rejects syntax in isolated worker',async()=>{
    assert.equal(await regexTest('سلام دنیا','سلام',workerFactory),true);assert.equal(await regexTest('متن','سلام',workerFactory),false);await assert.rejects(regexTest('الف','[',workerFactory));
});
test('pathological regex worker is terminated on timeout',async()=>{
    await assert.rejects(regexTest('a'.repeat(10000)+'!','(a+)+$',workerFactory),/مهلت/);
});
test('batch write hook can block edit after access revocation',async()=>{
    const response={curtimestamp:'t',query:{pages:[{title:'آزمون',ns:0,contentmodel:'wikitext',revisions:[{revid:1,timestamp:'t',slots:{main:{content:'قدیم'}}}]}]}};let writes=0;
    const api={get:async()=>response,post:async()=>({compare:{body:'diff'}}),postWithEditToken:async()=>{writes++;return {edit:{result:'Success'}};}};
    const s=new Session(api,'Example');s.setPage(validatePage(response));s.change('تازه');await s.compare('خلاصه');s.beforeWrite=async()=>{throw Error('revoked');};await assert.rejects(s.save('خلاصه',true));assert.equal(writes,0);
});
test('stop guard between preflight and write prevents sending an edit',async()=>{
    let stopped=false,writes=0;const response={curtimestamp:'t',query:{pages:[{title:'آزمون',ns:0,contentmodel:'wikitext',revisions:[{revid:1,timestamp:'t',slots:{main:{content:'قدیم'}}}]}]}};
    const api={get:async()=>{stopped=true;return response;},post:async()=>({compare:{body:'diff'}}),postWithEditToken:async()=>{writes++;}};
    const s=new Session(api,'Example');s.setPage(validatePage(response));s.change('تازه');await s.compare('خلاصه');s.beforeWrite=async()=>()=>{if(stopped)throw Error('stopped');};await assert.rejects(s.save('خلاصه',true));assert.equal(writes,0);
});

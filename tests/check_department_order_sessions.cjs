/* Check the actual session controller with an isolated storage/worker channel. */
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../scripts/department_monitor_wall.js'),'utf8');
const identity='c'.repeat(64),legacyA='solidcraftbot.order-demo.'+'a'.repeat(64);
const legacyB='solidcraftbot.order-demo.'+'b'.repeat(64);
const index='solidcraftbot.order-demo.active.v1.'+identity;
const stable='solidcraftbot.order-demo.journal.v1.'+identity;
const digest=value=>crypto.createHash('sha256').update(value).digest('hex');
const config=archive=>({archive_sha256:archive.repeat(64),profile:'model/work-order-pilot.json',
  profile_sha256:'d'.repeat(64),worker_url:'worker.mjs',python_url:'python/pyodide.mjs',archive_url:'runtime.zip'});

function environment(initial={},checks={},options={}){
  const values=new Map(Object.entries(initial)),writes=[],messages=[];
  const storage={
    get length(){return values.size;},key:i=>[...values.keys()][i]??null,
    getItem:key=>values.get(key)??null,
    setItem(key,value){
      if(options.failIndex&&key===index)throw Error('Storage quota');
      writes.push([key,value]);values.set(key,String(value));
    },
    removeItem(){throw Error('Stored journals must never be deleted');}
  };
  class Worker{
    constructor(){this.listeners={};}
    addEventListener(name,callback){this.listeners[name]=callback;}
    terminate(){this.terminated=true;}
    postMessage(message){
      messages.push(message);
      queueMicrotask(()=>{
        if(this.terminated)return;
        const reply={id:message.id};
        if(message.operation==='prepare')reply.result={identity,previous_identity:options.previous};
        else if(message.operation==='inspect'){
          options.onInspect?.(message,storage);
          const known=checks[message.database];
          reply.result=known==='incompatible'?{compatible:false,kind:'incompatible',message:'Pinned sources changed'}:
            known?{compatible:true,database_sha256:digest(message.database),order_ids:[known],events:4}:
            {compatible:false,kind:'invalid',message:'Corrupt journal'};
        }else if(message.operation==='init'){
          reply.result={mode:'synthetic_browser_session'};
          if(message.database===undefined)reply.database='new journal';
          options.onInit?.(message,storage);
        }else{
          reply.result={order:message.arguments?.order_id??'restored'};
          if(message.operation==='request')reply.database='updated journal';
        }
        this.listeners.message({data:reply});
      });
    }
  }
  const pageEvents={};
  const context=vm.createContext({URL,Worker,sessionStorage:storage,setTimeout,clearTimeout,
    document:{baseURI:'https://example.test/DIYLabBot/'},
    window:{addEventListener:(name,callback)=>{pageEvents[name]=callback;}}});
  vm.runInContext(source,context);
  const create=vm.runInContext('DepartmentOrderSession.create',context);
  return {create,values,writes,messages,storage,pageEvents};
}

async function check(){
  const names=[];
  {
    const previous='e'.repeat(64),oldIndex=index.replace(identity,previous),oldStable=stable.replace(identity,previous);
    for(const key of [oldStable,legacyA]){
      const env=environment({[oldIndex]:key,[key]:'cf01'},{cf01:'Single'},{previous});
      await env.create(config('b'))('read','IEGT');
      assert.deepEqual(env.writes,[]);
      assert.equal(env.messages.find(row=>row.operation==='init').database,'cf01');
    }
    const both=environment({[oldIndex]:oldStable,[oldStable]:'cf01',[index]:stable,[stable]:'fleet'},
      {cf01:'Single',fleet:'Fleet'},{previous});
    await both.create(config('b'))('read','IEGT');
    assert.equal(both.messages.find(row=>row.operation==='init').database,'fleet');
    assert.deepEqual(both.writes,[]);
    const missing=environment({[oldIndex]:oldStable},{},{previous});
    await assert.rejects(missing.create(config('b'))('read','IEGT'),/fehlt/);
    assert.deepEqual(missing.writes,[]);
    names.push('preserve verified CF01-only sessions and prefer an existing fleet session');
  }
  {
    const env=environment({}, {'new journal':'Order.New'});
    const first=env.create(config('a'));
    await first('read','IEGT');
    assert.equal(env.values.get(index),stable);
    assert.equal(env.values.get(stable),'new journal');
    const before=env.writes.length;
    await env.create(config('b'))('read','IEGT');
    assert.equal(env.writes.length,before,'A display/archive update cannot rewrite the journal');
    assert.equal(env.messages.filter(row=>row.operation==='init'&&row.database===undefined).length,1);
    assert.equal(env.messages.filter(row=>row.operation==='inspect').length,1,'An indexed journal is checked again');
    names.push('archive changes retain the checked stable journal');
  }
  {
    const env=environment({[legacyA]:'old journal'},{'old journal':'Order.Old'});
    const backend=env.create(config('b'));
    await backend('read','IEGT');
    assert.equal(env.values.get(index),legacyA);
    assert.equal(env.values.get(legacyA),'old journal');
    assert(!env.values.has(stable),'Legacy data is referenced without copying or migration');
    assert.deepEqual(env.writes,[[index,legacyA]]);
    await backend('request','IEGT',{order_id:'Next'});
    assert.equal(env.values.get(legacyA),'updated journal');
    names.push('legacy archive keys are reused without moving or rewriting their bytes');
  }
  {
    const env=environment({[legacyA]:'first',[legacyB]:'second'},{first:'First',second:'Second'});
    const backend=env.create(config('d'));
    let choice;
    await assert.rejects(backend('read','IEGT'),error=>{choice=error;return error.journals?.length===2;});
    assert.equal(env.messages.filter(row=>row.operation==='init').length,0);
    assert.deepEqual(env.writes,[]);
    await assert.rejects(backend.selectJournal('unverified'),/nicht zur Auswahl geprüft/);
    await backend.selectJournal(choice.journals.find(row=>row.order_ids[0]==='Second').key);
    await backend('read','IEGT');
    assert.equal(env.values.get(index),legacyB);
    assert.equal(env.values.get(legacyA),'first');
    assert.equal(env.values.get(legacyB),'second');
    assert.equal(env.messages.filter(row=>row.operation==='init').length,1);
    names.push('distinct compatible journals need explicit selection and are never merged');
  }
  {
    const env=environment({[legacyA]:'same',[legacyB]:'same'},{same:'Identical'});
    await env.create(config('d'))('read','IEGT');
    assert.equal(env.values.get(index),legacyA);
    assert.equal(env.values.get(legacyB),'same');
    names.push('byte-identical legacy copies need no ambiguous choice');
  }
  {
    const env=environment({[index]:legacyA,[legacyA]:'old',[legacyB]:'valid'},{old:'incompatible',valid:'Valid'});
    await assert.rejects(env.create(config('a'))('read','IEGT'),/mit diesen Quellen nicht geöffnet/);
    assert.deepEqual(env.writes,[]);
    assert.equal(env.messages.filter(row=>row.operation==='init').length,0,'No silent replacement of an incompatible active journal');
    names.push('source mismatch in the selected journal fails closed');
  }
  {
    const env=environment({[legacyA]:'foreign'},{foreign:'incompatible','new journal':'Fresh'});
    await env.create(config('d'))('read','IEGT');
    assert.equal(env.values.get(legacyA),'foreign');
    assert.equal(env.values.get(index),stable);
    assert.equal(env.values.get(stable),'new journal');
    names.push('a different contract gets separate fresh data without changing old data');
  }
  {
    const env=environment({[legacyA]:'corrupt'});
    await assert.rejects(env.create(config('a'))('read','IEGT'),/nicht prüfbar/);
    assert.deepEqual(env.writes,[]);
    assert.equal(env.messages.filter(row=>row.operation==='init').length,0);
    names.push('corruption is not hidden by creating an empty journal');
  }
  {
    const env=environment({[index]:legacyA});
    await assert.rejects(env.create(config('a'))('read','IEGT'),/fehlt/);
    assert.deepEqual(env.writes,[]);
    names.push('a dangling active pointer never creates replacement data');
  }
  {
    const env=environment({[legacyA]:'before'},{before:'Order'},
      {onInspect:(_,storage)=>storage.setItem(legacyA,'concurrent change')});
    await assert.rejects(env.create(config('b'))('read','IEGT'),/inzwischen verändert/);
    assert.equal(env.values.get(legacyA),'concurrent change');
    assert(!env.values.has(index));
    assert.equal(env.messages.filter(row=>row.operation==='init').length,0);
    names.push('changed data during validation cannot be overwritten');
  }
  {
    const env=environment({[legacyA]:'saved'},{saved:'Order'},{failIndex:true});
    await assert.rejects(env.create(config('b'))('read','IEGT'),/Storage quota/);
    assert.equal(env.values.get(legacyA),'saved');
    assert(!env.values.has(stable));
    names.push('storage failure preserves the selected original journal');
  }
  {
    const env=environment({[legacyA]:'saved'},{saved:'Order'});
    const backend=env.create(config('d'));
    await backend('read','IEGT');
    env.pageEvents.pageshow({persisted:true});
    await backend('read','IEGT');
    assert.equal(env.messages.filter(row=>row.operation==='inspect').length,2);
    assert.equal(env.messages.filter(row=>row.operation==='init'&&row.database===undefined).length,0);
    assert.equal(env.values.get(legacyA),'saved');
    names.push('back-forward cache restoration rechecks the persisted journal');
  }
  console.log(JSON.stringify({passed:true,checks:names}));
}

check().catch(error=>{console.error(error);process.exitCode=1;});

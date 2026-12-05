"use strict";
// 5.4.1: background refreshes keep saved records on screen and do not rewrite
// unchanged markup, so open details, focus and the Compact height survive.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const tick=async()=>{for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));};

async function fixture(t,{variant='full',lang='en'}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:false,features}}];
 const now=Date.now();const store={feeding:[{id:'f1',type:'bottle',amount:'90',timestamp:now-3600000}],diapers:[],sleep:[],lactation:[],growth:[],bf_sessions:[{id:'b1',side:'left',duration:300,timestamp:now-7200000}]};
 const gate={pending:null};let listener=null;
 const hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:false,is_active:true},
  connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async cb=>{listener=cb;return()=>{};}}),callWS:async r=>{
  if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};
  if(r.type==='ha_baby_tracker/list_children')return {children,version:'5.4.1'};
  if(r.type==='ha_baby_tracker/get_data'){if(gate.pending)await gate.pending;return {entry_id:r.entry_id,category:r.category,data:structuredClone(store[r.category]||[]),running_timers:{sleep:null,bf:null}};}
  throw Error('Unexpected '+r.type);}};
 const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({show_help:false,show_support:false,variant,...(variant==='full'?{}:{child:'a'})});
 card.hass=hass;await tick();
 t.after(()=>{card.remove();w.close();});
 const refresh=async(hold=false)=>{let release;if(hold)gate.pending=new Promise(r=>release=r);listener({data:{entry_id:'a',category:'diapers',operation:'added'}});await tick();return async()=>{gate.pending=null;release?.();await tick();};};
 return {w,card,root:card.shadowRoot,store,refresh};
}

test('a background refresh keeps History and summaries instead of a loading placeholder',async t=>{
 const f=await fixture(t);
 const status=()=>f.root.getElementById('historyStatus').textContent;
 assert.match(status(),/Entries: 2/);
 const finish=await f.refresh(true);
 assert.match(status(),/Entries: 2/,'stale-while-revalidate: no "Loading" over confirmed records');
 assert.match(f.root.getElementById('historyResults').textContent,/Bottle/);
 assert.doesNotMatch(f.root.getElementById('weeklyStats').textContent,/Loading saved records/);
 await finish();
 // A different child selection (new authority) still shows loading until confirmed.
 f.card._timerAuthorityEpochV3++;f.card._backendLoading=true;
 assert.equal(f.card._backendLoadingShownV541(),true);
});

test('an unchanged refresh writes nothing and keeps open details and focus',async t=>{
 const f=await fixture(t);
 const details=f.root.querySelector('#historyResults details');details.open=true;
 const list=f.root.getElementById('feedingList');const listNodes=[...list.children];
 const mutations=[];new f.w.MutationObserver(m=>mutations.push(...m)).observe(f.root,{childList:true,subtree:true,characterData:true});
 const finish=await f.refresh(true);await finish();
 assert.equal(mutations.length,0,'no DOM writes for identical data');
 assert.equal(f.root.querySelector('#historyResults details'),details);assert.equal(details.open,true);
 assert.deepEqual([...f.root.getElementById('feedingList').children],listNodes);
 // Changed data rewrites History but keeps the same record expanded and focused.
 details.querySelector('summary').focus();
 f.store.diapers.push({id:'d1',type:'wet',timestamp:Date.now()-60000});
 const done=await f.refresh(true);await done();
 const row=f.root.querySelector('[data-history-row] details[open]');
 assert.ok(row,'the expanded record stays expanded');assert.match(row.textContent,/Bottle/);
 assert.equal(f.root.activeElement,row.querySelector('summary'));
});

test('the breastfeeding display tick does not rewrite the saved sessions list',async t=>{
 const f=await fixture(t);
 const list=f.root.getElementById('bfSessionsList');const first=list.firstElementChild;assert.ok(first);
 for(let i=0;i<5;i++)f.card.updateBreastfeedingDisplay();
 assert.equal(list.firstElementChild,first);
});

test('the full-card tab strip position is restored synchronously on re-render',async t=>{
 const f=await fixture(t);
 const tabs=f.root.querySelector('.tabs');tabs.scrollLeft=40;
 let frames=0;const raf=f.w.requestAnimationFrame;f.w.requestAnimationFrame=cb=>{frames++;return raf(cb);};
 f.card._lastHtml='';f.card.renderCard();
 assert.equal(f.root.querySelector('.tabs').scrollLeft,tabs.scrollLeft);
 assert.doesNotMatch(source,/requestAnimationFrame\(\(\) => \{\s*const newTabsEl/);
});

for(const lang of ['en','pl']) test(`Compact quick choice and Undo share the facts slot so the card keeps its height (${lang})`,async t=>{
 const f=await fixture(t,{variant:'compact',lang});
 const slot=f.root.querySelector('.baby-small-slot');assert.ok(slot);
 assert.ok(slot.querySelector('.baby-small-facts'));assert.ok(slot.querySelector('[data-baby-toast]'));
 assert.ok(slot.nextElementSibling.classList.contains('baby-small-actions'));
 f.root.querySelector('[data-baby-quick="diapers"]').click();
 assert.equal(f.root.getElementById('baby-quick-panel').parentElement,slot);
 const css=f.root.querySelector('style').textContent;
 assert.match(css,/\.baby-small-slot\{display:grid;grid-template-columns:minmax\(0,1fr\)/);
 assert.match(css,/\.baby-small-slot>\*\{grid-area:1\/1/);
 assert.match(css,/ha-card\[data-baby-overlay\] \.baby-small-facts\{visibility:hidden\}/,'facts keep their space while hidden');
 assert.doesNotMatch(css,/ha-card\[data-baby-overlay\] \.baby-small-facts[^{]*\{display:none/);
});

test('prose wraps at word boundaries; anywhere is not used for card text',()=>{
 // Vendored shared modules (BEGIN/END blocks with a source hash) are owned elsewhere.
 const own=source.replace(/^\/\/ BEGIN [^\n]*source-sha256=[^]*?^\/\/ END [^\n]*$/gm,'');
 for(const selector of ['button','.history-record','.summary-note','.growth-detail','.baby-small-facts>span'])
  assert.doesNotMatch(own,new RegExp(selector.replace(/[.*+?^${}()|[\]\\>]/g,'\\$&')+'\\s*\\{[^}]*overflow-wrap:\\s*anywhere'),selector);
 assert.doesNotMatch(own,/ha-card\{[^}]*overflow-wrap:anywhere/);
});

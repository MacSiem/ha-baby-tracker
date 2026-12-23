"use strict";
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');const installDialog=require('./helpers/native-dialog.cjs');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');const tick=async()=>{for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));};
const WRITE=/ha_baby_tracker\/(add_|update_|delete_|timer_)/;

function fixture(t,config={},{lang='en',features:override={}}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;installDialog(w);w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true,...(override[k]||{})}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:false,features}}];
 const store={diapers:[],sleep:[],bf_sessions:[],timers:{sleep:null,bf:null}};let seq=0;
 const calls=[];const timeouts=[];
 const hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:false,is_active:true},connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callWS:async r=>{
  calls.push(r);
  if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};
  if(r.type==='ha_baby_tracker/list_children')return {children,version:'5.4.1'};
  if(r.type==='ha_baby_tracker/get_data')return {entry_id:r.entry_id,category:r.category,data:structuredClone(store[r.category]||[]),running_timers:structuredClone(store.timers)};
  if(r.type==='ha_baby_tracker/add_entries')return {entry_id:r.entry_id,entries:r.entries.map(({category,entry})=>{store[category].push({...entry});return {category,entry:features[category].read?{...entry}:{id:entry.id,redacted:true}};})};
  if(r.type==='ha_baby_tracker/delete_entry'){const before=store[r.category].length;store[r.category]=store[r.category].filter(x=>x.id!==r.record_id);return {entry_id:r.entry_id,deleted:store[r.category].length<before};}
  if(r.type==='ha_baby_tracker/timer_start'){store.timers[r.kind]??={startTime:Date.now()-1000,...(r.side?{side:r.side}:{})};return {entry_id:r.entry_id,timer:store.timers[r.kind]};}
  if(r.type==='ha_baby_tracker/timer_stop'){const timer=store.timers[r.kind];store.timers[r.kind]=null;const category=r.kind==='sleep'?'sleep':'bf_sessions';const entry={id:'rec-'+(++seq),startTime:timer.startTime,endTime:Date.now(),duration:1,timestamp:Date.now()};store[category].push(entry);return {entry_id:r.entry_id,category,entry};}
  throw Error('Unexpected '+r.type);
 }};
 const realTimeout=w.setTimeout.bind(w);w.setTimeout=(fn,ms,...args)=>{if(ms===30000){timeouts.push(fn);return 0;}return realTimeout(fn,ms,...args);};
 const card=w.document.createElement('ha-baby-tracker');card._lang=lang;card._backendAvailable=true;card._backendChecked=true;card.babies=structuredClone(children);
 w.document.body.append(card);card.setConfig({show_help:false,show_support:false,child:'a',variant:'compact',...config});card._hass=hass;card._lastSmallStructureV53=null;card.renderCard();
 t.after(()=>{card.remove();w.close();});
 return {w,card,calls,store,timeouts,writes:()=>calls.filter(r=>WRITE.test(r.type)),root:card.shadowRoot};
}

for(const lang of ['en','pl']) {
 test(`diaper is one choice → one add_entries, record shown, Undo → one delete_entry (${lang})`,async t=>{
  const f=fixture(t,{},{lang});const pl=lang==='pl';
  const opener=f.root.querySelector('[data-baby-quick="diapers"]');opener.focus();opener.click();
  const panel=f.root.getElementById('baby-quick-panel');assert.ok(panel);assert.equal(panel.getAttribute('role'),'group');assert.equal(opener.getAttribute('aria-expanded'),'true');
  const choices=[...panel.querySelectorAll('[data-baby-quick-choice]')].map(b=>b.textContent);assert.deepEqual(choices,pl?['Mokra','Brudna','Obie']:['Wet','Dirty','Both']);
  assert.ok(panel.querySelector('[data-baby-quick-more]'));assert.equal(f.root.activeElement,panel.querySelector('button'));
  const card=f.root.querySelector('ha-card');assert.ok(card.hasAttribute('data-baby-overlay'),'choice replaces the facts to keep four rows');assert.ok(panel.parentElement.classList.contains('baby-small-slot'),'choice shares the facts slot so the card keeps its height');assert.ok(panel.parentElement.nextElementSibling.classList.contains('baby-small-actions'));
  panel.querySelector('[data-baby-quick-choice="dirty"]').click();await tick();
  const writes=f.writes();assert.equal(writes.length,1);assert.equal(writes[0].type,'ha_baby_tracker/add_entries');assert.equal(writes[0].entries.length,1);assert.equal(writes[0].entries[0].category,'diapers');assert.equal(writes[0].entries[0].entry.type,'dirty');assert.equal(writes[0].entry_id,'a');
  assert.equal(f.store.diapers.length,1);const id=f.store.diapers[0].id;
  assert.deepEqual(Array.from(f.card.diapersData.get('a'),r=>r.id),[id]);assert.equal(f.root.getElementById('baby-quick-panel'),null);assert.equal(f.root.activeElement,opener);assert.equal(opener.getAttribute('aria-expanded'),'false');
  const live=f.root.querySelector('[data-baby-toast-text]');assert.equal(live.getAttribute('role'),'status');assert.equal(live.getAttribute('aria-live'),'polite');
  assert.match(live.textContent,pl?/Zapisano: pielucha brudna/:/Saved: diaper dirty/);
  assert.notEqual(f.root.querySelector('[data-baby-fact="diapers"]').textContent,pl?'Brak wpisu':'No record');
  const undo=f.root.querySelector('[data-baby-undo]');assert.equal(undo.hidden,false);assert.equal(undo.textContent,pl?'Cofnij':'Undo');
  assert.ok(f.timeouts.length,'toast lasts 30 s');assert.ok(card.hasAttribute('data-baby-overlay'));
  undo.click();await tick();
  const after=f.writes();assert.equal(after.length,2);assert.equal(after[1].type,'ha_baby_tracker/delete_entry');assert.equal(after[1].record_id,id);assert.equal(after[1].category,'diapers');
  assert.equal(f.store.diapers.length,0);assert.equal(f.card.diapersData.get('a').length,0);assert.equal(undo.hidden,true);assert.match(live.textContent,pl?/Cofnięto/:/undone/);
  undo.click();await tick();assert.equal(f.writes().length,2,'a second Undo cannot delete twice');
  f.timeouts.at(-1)();assert.equal(card.hasAttribute('data-baby-overlay'),false);
 });
}

test('Undo expires with the 30 s toast and cannot delete afterwards',async t=>{
 const f=fixture(t);f.root.querySelector('[data-baby-quick="diapers"]').click();f.root.querySelector('[data-baby-quick-choice="wet"]').click();await tick();
 f.timeouts.at(-1)();const undo=f.root.querySelector('[data-baby-undo]');assert.equal(undo.hidden,true);assert.equal(f.root.querySelector('[data-baby-toast-text]').textContent,'');
 await f.card._undoQuickV54();assert.equal(f.writes().filter(r=>/delete/.test(r.type)).length,0);assert.equal(f.store.diapers.length,1);
});

test('sleep is one tap to start and one tap to stop, each one timer write',async t=>{
 const f=fixture(t);const button=f.root.querySelector('[data-baby-quick="sleep"]');assert.equal(button.hasAttribute('aria-expanded'),false);
 assert.match(button.textContent,/Start sleep/);button.click();await tick();
 assert.deepEqual(f.writes().map(r=>[r.type,r.kind]),[['ha_baby_tracker/timer_start','sleep']]);assert.ok(f.card.sleepStartTime);assert.match(button.textContent,/Stop sleep/);assert.match(button.getAttribute('aria-label'),/Stop sleep/);
 assert.match(f.root.querySelector('[data-baby-toast-text]').textContent,/Sleep started/);
 button.click();await tick();
 assert.deepEqual(f.writes().map(r=>[r.type,r.kind]),[['ha_baby_tracker/timer_start','sleep'],['ha_baby_tracker/timer_stop','sleep']]);
 assert.equal(f.card.sleepStartTime,null);assert.equal(f.store.sleep.length,1);assert.match(button.textContent,/Start sleep/);assert.match(f.root.querySelector('[data-baby-toast-text]').textContent,/Sleep stopped/);
});

test('breastfeeding left/right starts the existing timer and More… still opens the diary',async t=>{
 const f=fixture(t);const opener=f.root.querySelector('[data-baby-quick="feeding"]');opener.click();
 const panel=f.root.getElementById('baby-quick-panel');assert.deepEqual([...panel.querySelectorAll('[data-baby-quick-choice]')].map(b=>b.dataset.babyQuickChoice),['left','right']);
 panel.querySelector('[data-baby-quick-choice="left"]').click();await tick();
 assert.deepEqual(f.writes().map(r=>[r.type,r.kind,r.side]),[['ha_baby_tracker/timer_start','bf','left']]);assert.equal(f.card._bfCurrentSide,'left');
 opener.click();assert.equal(f.root.querySelector('[data-baby-quick-choice="left"]').getAttribute('aria-pressed'),'true');
 f.root.querySelector('[data-baby-quick-more]').click();await tick();assert.ok(f.w.document.querySelector('dialog[data-baby-diary]'));assert.equal(f.writes().length,1);
});

test('Escape and Cancel close the chooser without writing and return focus',t=>{
 const f=fixture(t,{},{lang:'pl'});const opener=f.root.querySelector('[data-baby-quick="diapers"]');opener.click();
 f.root.getElementById('baby-quick-panel').dispatchEvent(new f.w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
 assert.equal(f.root.getElementById('baby-quick-panel'),null);assert.equal(f.root.activeElement,opener);
 opener.click();f.root.querySelector('[data-baby-quick-cancel]').click();assert.equal(f.root.getElementById('baby-quick-panel'),null);assert.equal(f.writes().length,0);
});

test('execute permission still gates one-tap writes; read-only denial hides the saved content but keeps Undo',async t=>{
 const denied=fixture(t,{},{features:{diapers:{execute:false},sleep:{execute:false}}});
 for(const tab of ['diapers','sleep']){const b=denied.root.querySelector(`[data-baby-quick="${tab}"]`);assert.equal(b.disabled,true);b.click();await denied.card._quickActionV54(tab,b);}
 assert.equal(denied.root.getElementById('baby-quick-panel'),null);assert.equal(denied.writes().length,0);
 const blind=fixture(t,{},{features:{diapers:{read:false}}});blind.root.querySelector('[data-baby-quick="diapers"]').click();blind.root.querySelector('[data-baby-quick-choice="wet"]').click();await tick();
 assert.equal(blind.writes().length,1);assert.equal(blind.card.diapersData.get('a')?.length||0,0);assert.equal(blind.root.querySelector('[data-baby-undo]').hidden,false);
});

test('tile + opens the breast chooser in place and buttons keep 44 px targets',async t=>{
 const f=fixture(t,{variant:'tile'});const plus=f.root.querySelector('[data-baby-quick="feeding"]');plus.click();
 const left=f.root.querySelector('[data-baby-quick-choice="left"]');assert.equal(left.textContent,'L');assert.equal(left.getAttribute('aria-label'),'Left breast');assert.equal(f.root.querySelector('[data-baby-quick-cancel]').getAttribute('aria-label'),'Cancel');
 assert.ok(f.root.querySelector('ha-card').hasAttribute('data-baby-choosing'));f.root.querySelector('[data-baby-quick-choice="right"]').click();await tick();
 assert.deepEqual(f.writes().map(r=>[r.type,r.side]),[['ha_baby_tracker/timer_start','right']]);assert.equal(f.root.querySelector('ha-card').hasAttribute('data-baby-choosing'),false);
 const css=f.root.querySelector('style').textContent;assert.match(css,/button\{box-sizing:border-box;min-width:44px;min-height:44px/);
});

test('without the integration the quick buttons keep opening the diary and write nothing',async t=>{
 const f=fixture(t);f.card._backendAvailable=false;f.card._backendDetectionFailed=false;f.card._backendChecked=true;
 const opened=[];f.card._openDiaryV53=(tab)=>{opened.push(tab);return true;};
 f.card._quickActionV54('diapers',f.root.querySelector('[data-baby-quick="diapers"]'));await tick();
 assert.deepEqual(opened,['diapers']);assert.equal(f.writes().length,0);
});


test('the open quick action is marked, so the primary Feed button does not look like the open panel',async t=>{
 const f=fixture(t,{},{lang:'en'});
 const css=[...f.root.querySelectorAll('style')].map(s=>s.textContent).join('\n');
 assert.match(css,/\[data-baby-quick\]\[aria-expanded="true"\]\{[^}]*box-shadow:inset/);
 const opener=f.root.querySelector('[data-baby-quick="diapers"]');opener.click();
 assert.equal(opener.getAttribute('aria-expanded'),'true');
 const marked=[...f.root.querySelectorAll('[data-baby-quick][aria-expanded="true"]')];
 assert.deepEqual(marked,[opener]);
});

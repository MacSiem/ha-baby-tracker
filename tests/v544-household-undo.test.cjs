"use strict";
// 5.4.4 (V6/V7): household members see admin-only controls greyed out with the
// reason; a double tap saves once; a saved form can be undone for 30 s (one delete per record).
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const tick=async()=>{for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));};

function fixture(t,{lang='en',admin=false,diaperExecute=true}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:k==='diapers'?diaperExecute:true}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:admin,features}}];
 const store={diapers:[]};let seq=0;const calls=[];let release=null;
 const hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:admin,is_active:true},
  connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callWS:async r=>{
   calls.push(r);
   if(r.type==='ha_baby_tracker/add_entries'){await new Promise(resolve=>{release=resolve;});const entries=r.entries.map(item=>({category:item.category,entry:{...item.entry,id:'rec-'+(++seq)}}));for(const item of entries)store[item.category].push(item.entry);return {entry_id:r.entry_id,entries};}
   if(r.type==='ha_baby_tracker/delete_entry'){const before=store[r.category].length;store[r.category]=store[r.category].filter(x=>x.id!==r.record_id);return {entry_id:r.entry_id,deleted:store[r.category].length<before};}
   return {};
  }};
 const card=w.document.createElement('ha-baby-tracker');card._lang=lang;card._backendAvailable=true;card._backendChecked=true;card.babies=structuredClone(children);
 w.document.body.append(card);card.setConfig({show_help:false,show_support:false,child:'a',variant:'full'});card._hass=hass;card.selectedTab='diapers';card.renderCard();
 t.after(()=>{card.remove();w.close();});
 return {w,card,calls,store,root:card.shadowRoot,release:()=>release?.()};
}

for (const lang of ['en','pl']) {
 test(`household member sees greyed-out admin controls with the reason (${lang})`,t=>{
  const f=fixture(t,{lang});f.card.selectedTab='config';f.card._lastHtml='';f.card.renderCard();
  const locked=f.root.querySelector('#config-tab .baby-locked');assert.ok(locked,'locked block shown');
  assert.equal(locked.getAttribute('aria-disabled'),'true');assert.ok(locked.querySelector('button').disabled);
  assert.match(locked.textContent,lang==='pl'?/Tylko administrator/:/Only an administrator/);
  assert.equal(f.root.querySelector('#config-tab .manage-children-link'),null);
 });
 test(`a category the member may read but not log explains it visibly (${lang})`,t=>{
  const f=fixture(t,{lang,diaperExecute:false});
  const note=f.root.querySelector('#diapers-tab .baby-locked[role="note"]');assert.ok(note);
  assert.match(note.textContent,lang==='pl'?/poproś administratora/:/ask an administrator/);
 });
}

test('administrator keeps the manage link and no locked block',t=>{
 const f=fixture(t,{admin:true});f.card.selectedTab='config';f.card._lastHtml='';f.card.renderCard();
 assert.ok(f.root.querySelector('#config-tab .manage-children-link'));
 assert.equal(f.root.querySelector('#config-tab .baby-locked'),null);
});

test('double tap on Add saves once; Undo deletes the record once',async t=>{
 const f=fixture(t);f.root.getElementById('diapersTime').value='09:00';
 const delays=[],real=f.w.setTimeout.bind(f.w);f.w.setTimeout=(fn,ms,...a)=>{delays.push(ms);return real(fn,ms,...a);};
 const first=f.card.addDiapers(),second=f.card.addDiapers();await tick();
 f.release();await first;await second;await tick();
 assert.equal(f.calls.filter(r=>r.type==='ha_baby_tracker/add_entries').length,1);
 assert.equal(f.store.diapers.length,1);
 const box=f.root.querySelector('[data-baby-undo-v544]');assert.ok(box,'undo offered');
 assert.ok(delays.includes(30000),'Undo stays for 30 s');
 const undo=box.querySelector('button');assert.equal(undo.textContent,'Undo');
 undo.click();undo.click();await tick();
 assert.equal(f.calls.filter(r=>r.type==='ha_baby_tracker/delete_entry').length,1);
 assert.equal(f.store.diapers.length,0);
 assert.equal(f.root.querySelector('[data-baby-undo-v544]'),null);
 assert.equal(f.card.diapersData.get('a').length,0);
});

"use strict";
// 5.4.4: an empty or unknown value says why and what to do, instead of a bare "—".
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const NOW=Date.parse('2026-12-16T10:00:00Z');

function fixture(t,{variant='compact',lang='en',hide=[],feeding=[]}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;
 w.eval(source);w.Date.now=()=>NOW;
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:!hide.includes(k),read:!hide.includes(k),execute:!hide.includes(k)}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:false,features}}];
 const hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:false,is_active:true},
  connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callWS:async r=>{throw Error('Unexpected '+r.type);}};
 const card=w.document.createElement('ha-baby-tracker');card._lang=lang;card._backendAvailable=true;card._backendChecked=true;card.babies=structuredClone(children);
 w.document.body.append(card);card.setConfig({show_help:false,show_support:false,child:'a',variant});card._hass=hass;
 card.feedingData.set('a',feeding);
 card._lastSmallStructureV53=null;card.renderCard();
 t.after(()=>{card.remove();w.close();});
 return {w,card,root:card.shadowRoot};
}
const fact=(f,key)=>f.root.querySelector(`[data-baby-fact="${key}"]`);

for (const lang of ['en','pl']) {
 test(`hidden category says it is hidden by access rules (${lang})`,t=>{
  const f=fixture(t,{lang,hide:['diapers']});f.card._updateSmallFactsV53();
  const node=fact(f,'diapers');assert.ok(node);
  assert.equal(node.textContent,lang==='pl'?'Ukryte':'Hidden');
  assert.match(node.title,lang==='pl'?/zasady dostępu.*administratora/:/access rules.*administrator/);
 });
 test(`no record yet explains how to start (${lang})`,t=>{
  const f=fixture(t,{lang});f.card._updateSmallFactsV53();
  const node=fact(f,'feeding');assert.ok(node);
  assert.equal(node.textContent,lang==='pl'?'Brak wpisu':'No record');
  assert.match(node.title,lang==='pl'?/Dodaj pierwszy/:/Add the first record/);
 });
 test(`weekly rhythm without any feeding says so (${lang})`,t=>{
  const f=fixture(t,{lang,variant:'full'});let container=f.root.getElementById('weeklyStats');
  if(!container){container=f.w.document.createElement('div');container.id='weeklyStats';f.root.append(container);}
  f.card.updateWeeklyStats(NOW);
  assert.match(container.textContent,lang==='pl'?/Brak zapisanego karmienia/:/No feeding saved yet/);
 });
}

test('no children: tells an administrator where to add or enable a child',t=>{
 const f=fixture(t);f.card.babies=[];f.card._lastHtml='';f.card.renderCard();
 assert.match(f.root.textContent,/No children available\. An administrator can add a child, or enable a disabled one/);
});

test('a failed read says what to do',t=>{
 const f=fixture(t);f.card._historyLoadFailed=true;
 assert.match(f.card._savedRecordsReadNoticeV3(),/could not be loaded\. Check the connection to Home Assistant/);
});

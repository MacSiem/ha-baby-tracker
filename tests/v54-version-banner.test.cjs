"use strict";
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');const tick=async()=>{for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));};
const cardVersion=source.match(/const HA_BABY_TRACKER_VERSION = '([^']+)'/)[1];
const backendVersion=fs.readFileSync('custom_components/ha_baby_tracker/const.py','utf8').match(/^VERSION = "([^"]+)"/m)[1];

async function fixture(t,{version,variant='compact',lang='en'}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const listed={children:[{entry_id:'a',name:'Alex',capabilities:{revision:0,can_manage:false,features}}],...(version===undefined?{}:{version})};
 const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({variant,show_help:false,show_support:false});
 card.hass={states:{},themes:{},config:{time_zone:'UTC'},language:lang,locale:{language:lang},user:{id:'u',is_admin:false,is_active:true},connection:{connected:true,subscribeMessage:async()=>()=>{}},callWS:async r=>{
  if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};if(r.type==='ha_baby_tracker/list_children')return listed;
  if(r.type==='ha_baby_tracker/get_data')return {entry_id:'a',category:r.category,data:[],running_timers:{sleep:null,bf:null}};throw Error('Unexpected '+r.type);}};
 await tick();t.after(()=>{card.remove();w.close();});return {w,card,root:card.shadowRoot};
}

test('card and integration ship the same version',()=>{assert.equal(cardVersion,backendVersion);});

// 5.4.2: a card and an integration of different versions are a supported pair
// (a newer Dashboard download next to an older integration, or the other way
// round). The card shows no banner and asks for no manual step.
for(const variant of ['compact','full','tile']) {
 for(const version of [cardVersion,'9.9.9','5.4.1',undefined]) {
  test(`backend version ${version} shows no banner and the card works (${variant})`,async t=>{
   const f=await fixture(t,{version,variant});assert.equal(f.card._backendAvailable,true);
   assert.equal(f.root.querySelector('[data-baby-version-banner]'),null);
   assert.doesNotMatch(f.root.textContent,/ha-baby-tracker\.js|Odśwież stronę|Reload the page/);
   f.card.renderCard();assert.equal(f.root.querySelector('[data-baby-version-banner]'),null);
   assert.ok(f.root.querySelector('ha-card'));
  });
 }
}

test('Polish card with a backend before 5.4.0 shows no banner either',async t=>{
 const f=await fixture(t,{version:undefined,lang:'pl'});assert.equal(f.root.querySelector('[data-baby-version-banner]'),null);
 assert.equal(f.card._backendVersionV54,'');
});

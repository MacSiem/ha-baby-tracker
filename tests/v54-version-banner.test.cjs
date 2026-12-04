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

for(const variant of ['compact','full','tile']) {
 test(`matching backend version shows no banner (${variant})`,async t=>{
  const f=await fixture(t,{version:cardVersion,variant});assert.equal(f.card._backendAvailable,true);assert.equal(f.root.querySelector('[data-baby-version-banner]'),null);
 });
 test(`different backend version shows a reload / remove-old-resource banner (${variant})`,async t=>{
  const f=await fixture(t,{version:'9.9.9',variant});const banner=f.root.querySelector('[data-baby-version-banner]');assert.ok(banner);
  assert.equal(banner.getAttribute('role'),'status');assert.equal(banner.parentElement.tagName,'HA-CARD');
  assert.match(banner.textContent,new RegExp(`${cardVersion.replace(/\./g,'\\.')}.*9\\.9\\.9`));assert.match(banner.textContent,/ha-baby-tracker\.js/);
  f.card.renderCard();assert.equal(f.root.querySelectorAll('[data-baby-version-banner]').length,1);
 });
}

test('a backend without a version field (before 5.4.0) is a mismatch; Reload reloads the page (pl)',async t=>{
 const f=await fixture(t,{version:undefined,lang:'pl'});const banner=f.root.querySelector('[data-baby-version-banner]');assert.ok(banner);
 assert.match(banner.textContent,/starsza niż 5\.4\.0/);assert.match(banner.textContent,/Odśwież stronę/);
 let reloaded=0;const button=banner.querySelector('[data-baby-version-reload]');assert.equal(button.textContent,'Odśwież');
 f.card._reloadPageV54=()=>{reloaded++;};button.click();assert.equal(reloaded,1);
});

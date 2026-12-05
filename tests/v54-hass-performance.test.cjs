"use strict";
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const {JSDOM}=require('jsdom');
const bundle='custom_components/ha_baby_tracker/www/ha-baby-tracker.js';const source=fs.readFileSync(bundle,'utf8');
const tick=async()=>{for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));};

function fixture(t,config={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const realStyle=w.getComputedStyle.bind(w);const styleCalls={count:0};w.getComputedStyle=(...args)=>{styleCalls.count++;return realStyle(...args);};
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:false,features}}];
 const calls=[];const themes={darkMode:false,theme:'default'};
 const base={states:{},themes,config:{time_zone:'UTC'},locale:{language:'en',time_format:'24'},user:{id:'parent',is_admin:false,is_active:true},connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callWS:async r=>{
  calls.push(r);if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};if(r.type==='ha_baby_tracker/list_children')return {children,version:'5.4.1'};if(r.type==='ha_baby_tracker/get_data')return {entry_id:r.entry_id,category:r.category,data:[],running_timers:{sleep:null,bf:null}};throw Error('Unexpected '+r.type);
 }};
 const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({show_help:false,show_support:false,...config});
 t.after(()=>{card.remove();w.close();});return {w,card,calls,base,themes,styleCalls};
}

for(const variant of ['full','compact']) {
 test(`100 hass pushes with unchanged themes read no computed style and render nothing (${variant})`,async t=>{
  const f=fixture(t,{variant});f.card.hass={...f.base,states:{'sensor.x':{state:'0'}}};await tick();
  f.card.hass={...f.base};await tick();
  let renders=0;const render=f.card.renderCard.bind(f.card);f.card.renderCard=(...args)=>{renders++;return render(...args);};
  f.styleCalls.count=0;
  for(let i=1;i<=100;i++)f.card.hass={...f.base,states:{'sensor.x':{state:String(i)}}};
  await tick();
  assert.equal(f.styleCalls.count,0);assert.equal(renders,0);
  // A real theme change is still applied, once.
  f.card.hass={...f.base,themes:{darkMode:true,theme:'dark'}};assert.equal(f.styleCalls.count,1);assert.equal(f.card.style.colorScheme,'dark');
  // A language change re-renders once.
  f.card.hass={...f.base,themes:f.card.hass.themes,language:'pl',locale:{...f.base.locale,language:'pl'}};await tick();
  assert.equal(renders,1);assert.equal(f.card._lang,'pl');
 });
}

test('a different user or connection re-renders while state-only pushes do not',async t=>{
 const f=fixture(t,{variant:'compact'});f.card.hass=f.base;await tick();
 let renders=0;const render=f.card.renderCard.bind(f.card);f.card.renderCard=(...args)=>{renders++;return render(...args);};
 f.card.hass={...f.base,states:{'light.a':{state:'on'}}};assert.equal(renders,0);
 f.card.hass={...f.base,user:{...f.base.user,id:'other'}};assert.ok(renders>=1);
});

test('reattaching the card computes the theme again and resumes a known running timer display',async t=>{
 const f=fixture(t,{variant:'compact'});f.card.hass=f.base;await tick();
 f.card.sleepStartTime=Date.now()-120000;f.card.sleepTimer=f.w.setInterval(()=>{},1000);
 f.card.remove();assert.equal(f.card.sleepTimer,null);
 f.styleCalls.count=0;f.w.document.body.append(f.card);assert.equal(f.styleCalls.count,1);assert.ok(f.card.sleepTimer);
 f.card._applyBackendTimers({sleep:null,bf:null});assert.equal(f.card.sleepStartTime,null);
 f.card.remove();f.w.document.body.append(f.card);assert.equal(f.card.sleepTimer,null);
});

test('timer displays tick once per second, never every 100 ms, in the card and panel bundle',()=>{
 const files=[bundle,...fs.readdirSync('shared').filter(name=>name.endsWith('.js')).map(name=>path.join('shared',name))];
 for(const file of files){const text=fs.readFileSync(file,'utf8');assert.doesNotMatch(text,/setInterval\([^;]*?,\s*100\s*\)/,file);}
 assert.match(source,/setInterval\(\(\) => this\.updateSleepTimerDisplay\(\), 1000\)/);
 assert.match(source,/setInterval\(\(\) => this\.updateBreastfeedingDisplay\(\), 1000\)/);
});

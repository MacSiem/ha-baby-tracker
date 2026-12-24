"use strict";
// 5.4.1 QA fixes: the Compact quick choice never changes the card height, and
// sleep durations are shown in whole minutes.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const tick=async()=>{for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));};

async function fixture(t,{variant='compact',lang='en'}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:false,features}}];
 const hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:false,is_active:true},
  connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callWS:async r=>{
  if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};
  if(r.type==='ha_baby_tracker/list_children')return {children,version:'5.4.1'};
  if(r.type==='ha_baby_tracker/get_data')return {entry_id:r.entry_id,category:r.category,data:[],running_timers:{sleep:null,bf:null}};
  throw Error('Unexpected '+r.type);}};
 const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({show_help:false,show_support:false,variant,...(variant==='full'?{}:{child:'a'})});
 card.hass=hass;await tick();
 t.after(()=>{card.remove();w.close();});
 return {w,card,root:card.shadowRoot};
}

// Top-level rules only (container queries change labels, not the slot box).
function rules(css) {
 const map=new Map();
 for(const rule of css.replace(/@container[^{]*\{((?:[^{}]*\{[^}]*\})*)\}/g,'').split('}')){
  const [selector,body='']=rule.split('{');if(!selector.trim())continue;
  for(const one of selector.split(','))map.set(one.trim(),(map.get(one.trim())||'')+body+';');
 }
 return map;
}

for(const lang of ['en','pl']) test(`Compact quick choice and Undo are laid over the facts and never grow the card (${lang})`,async t=>{
 const f=await fixture(t,{lang});
 f.root.querySelector('[data-baby-quick="diapers"]').click();
 const panel=f.root.getElementById('baby-quick-panel'),slot=f.root.querySelector('.baby-small-slot');
 assert.equal(panel.parentElement,slot);
 assert.equal(panel.querySelectorAll('button').length,5,'Wet, Dirty, Both, More… and Cancel');
 const css=rules(f.root.querySelector('style').textContent);
 // The slot is the positioning box; its height comes from the facts alone.
 assert.match(css.get('.baby-small-slot'),/position:relative/);
 assert.doesNotMatch(css.get('.baby-small-facts')||'',/position:absolute/);
 assert.match(css.get('ha-card[data-baby-overlay] .baby-small-facts'),/visibility:hidden/,'hidden facts still reserve the height');
 // Choice: out of flow, exactly over the slot (5 px reach keeps focus rings visible), scrolls if it needs more rows.
 const choice=css.get('.baby-small-slot>.baby-quick-panel');
 assert.match(choice,/position:absolute/);assert.match(choice,/inset:-5px/);assert.match(choice,/padding:5px/);
 assert.match(choice,/box-sizing:border-box/);assert.match(choice,/overflow-y:auto/);assert.match(choice,/align-content:flex-start/);
 // Undo message: out of flow, never taller than the slot.
 const toast=css.get('.baby-small-slot>.baby-quick-toast[data-open]');
 assert.match(toast,/position:absolute/);assert.match(toast,/max-height:100%/);assert.match(toast,/overflow-y:auto/);
 // Touch targets stay 44 px.
 assert.match(css.get('button'),/min-width:44px;min-height:44px/);
 assert.doesNotMatch(css.get('.baby-quick-panel button')||'',/min-height|height:/);
});

test('sleep durations are whole minutes in EN and PL',async t=>{
 const f=await fixture(t,{variant:'full'});
 const cases=[[60.05,'1 h 0 min'],[59.6,'1 h 0 min'],[125.4,'2 h 5 min'],[0.3,'<1 min'],[0,'0 min'],[20,'20 min'],['47.96','48 min'],[null,'Missing duration']];
 for(const [value,expected] of cases)assert.equal(f.card._sleepDurationLabel(value),expected,String(value));
 f.card._lang='pl';
 assert.equal(f.card._sleepDurationLabel(60.05),'1 h 0 min');assert.equal(f.card._sleepDurationLabel(0.3),'<1 min');assert.equal(f.card._sleepDurationLabel(null),'Brak czasu snu');
 assert.doesNotMatch(source,/id="totalSleep">0h 0m/);
});

test('the Sleep tab total and list show whole minutes for fractional records',async t=>{
 const f=await fixture(t,{variant:'full'});const card=f.card,root=f.root;
 const now=Date.now(),start=now-2*3600000;
 const day=new Date(start).toISOString().slice(0,10); // the zone of this Home Assistant is UTC
 if(new Date(now).toISOString().slice(0,10)!==day)return; // midnight boundary: covered by the label test
 card.sleepData.set(card.getCurrentBaby(),[
  {id:'s1',startTime:start,endTime:start+60.05*60000,duration:60.05,date:day},
  {id:'s2',startTime:start+90*60000,endTime:start+90*60000+18000,duration:0.3,date:day},
 ]);
 card.updateSleepList();
 const total=root.getElementById('totalSleep').textContent;
 assert.doesNotMatch(total,/\d\.\d|0h 0m/);assert.equal(total,'1 h 0 min');
 const list=root.getElementById('sleepList').textContent;
 assert.match(list,/1 h 0 min/);assert.match(list,/<1 min/);assert.doesNotMatch(list,/\d+\.\d+m|0h 0m/);
});

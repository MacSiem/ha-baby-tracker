"use strict";
// The space bar in a real browser: in the diary opened with it from a small card every
// control answers to a short and to a held press, once. jsdom has no key activation.
// Skipped without playwright-core and Chrome; BT_PLAYWRIGHT_CORE and BT_CHROME point at them.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {join}=require('node:path');
let chromium;try{({chromium}=require(process.env.BT_PLAYWRIGHT_CORE||'playwright-core'));}catch(_){}
const executablePath=process.env.BT_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const skip=!(chromium&&fs.existsSync(executablePath));
const source=fs.readFileSync(process.env.BT_CARD||join(__dirname,'../custom_components/ha_baby_tracker/www/ha-baby-tracker.js'),'utf8');

// native: Home Assistant shows the inner window; otherwise the card shows its own.
function page({variant,native}) {
 // Every click, before the card can drop it: a second one for one press must be seen here.
 window.clicks=0;window.addEventListener('click',()=>window.clicks++,true);
 const on={visible:true,read:true,execute:true},features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,on]));
 const store=window.store={},rows=c=>store[c]||=[];window.saves=[];
 const connection=Object.assign(new EventTarget(),{connected:true,socket:{readyState:1},subscribeMessage:async()=>()=>{}});
 const callWS=async r=>{const name=r.type.split('/')[1];
  if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker'],time_zone:'UTC'};
  if(r.type==='lovelace/dashboards/list')return [{url_path:'d1',title:'Home',mode:'storage'}];
  if(r.type.startsWith('lovelace/'))return {views:[{title:'One',path:'one',cards:[]}]};
  if(name==='list_children')return {version:'5.4.5',children:[{entry_id:'a',name:'Ala',date_of_birth:'2026-10-01',capabilities:{revision:0,can_manage:true,features}}]};
  if(name==='get_data')return {entry_id:'a',category:r.category,data:structuredClone(rows(r.category)),running_timers:{sleep:null,bf:null}};
  if(name==='add_entries'){window.saves.push(name);return {entry_id:'a',entries:r.entries.map(x=>{rows(x.category).push(x.entry);return x;})};}
  if(name==='delete_entry'){window.saves.push(name);store[r.category]=rows(r.category).filter(x=>x.id!==r.record_id);return {deleted:true};}
  if(name==='get_export')return {entry_id:'a',revision:0,data:Object.fromEntries(['feeding','diapers','sleep','growth','lactation','bf_sessions'].map(c=>[c,rows(c)])),omitted_categories:[],running_timers:{sleep:null,bf:null}};
  throw Object.assign(Error('no'),{code:'unknown_command'});};
 const hass={states:{},themes:{},panels:{d1:{component_name:'lovelace',url_path:'d1',title:'Home',config:{mode:'storage'}}},config:{time_zone:'UTC',components:['ha_baby_tracker']},language:'en',locale:{language:'en',time_format:'24'},user:{id:'p',is_admin:true,is_active:true},connection,callWS,callApi:async()=>({}),callService:async()=>({})};
 const ha=document.createElement('home-assistant');ha.hass=hass;ha.provideHass=e=>{e.hass=hass;};document.body.append(ha);
 if(native)ha.addEventListener('show-dialog',async({detail})=>{await detail.dialogImport?.();const e=document.createElement(detail.dialogTag);e.hass=hass;document.body.append(e);e.showDialog(detail.dialogParams);e.addEventListener('dialog-closed',()=>e.remove());});
 const card=document.createElement('ha-baby-tracker');(native?ha:document.body).append(card);card.setConfig({type:'custom:ha-baby-tracker',variant,show_help:false,show_support:false});card.hass=hass;
}

for(const variant of ['compact','tile'])for(const native of [true,false])test(`space bar in the diary opened from a ${variant} card, ${native?'window of Home Assistant':'own window'}`,{skip:skip&&'needs playwright-core and Chrome',timeout:240000},async()=>{
 const browser=await chromium.launch({headless:true,executablePath});
 try{for(const held of [false,true]){
  const p=await browser.newPage({viewport:{width:390,height:900}});p.setDefaultTimeout(8000);await p.route('http://card.test/**',r=>r.fulfill({contentType:'text/html',body:'<!doctype html><body></body>'}));
  await p.goto('http://card.test/lovelace/one');await p.addScriptTag({content:source});await p.evaluate(page,{variant,native});await p.waitForTimeout(600);
  const diary=p.locator('dialog[data-baby-diary]'),cell=held?'held':'short';
  const press=async(node,clicks=1)=>{await node.focus();await p.evaluate(()=>{window.clicks=0;});await p.keyboard.down(' ');if(held){await p.waitForTimeout(400);for(let i=0;i<15;i++){await p.keyboard.down(' ');await p.waitForTimeout(33);}}await p.keyboard.up(' ');await p.waitForTimeout(300);assert.equal(await p.evaluate(()=>window.clicks),clicks,cell+': clicks of one press on '+node);};
  const saves=()=>p.evaluate(()=>window.saves.splice(0).join());
  await press(p.locator('[data-baby-open]'));assert.equal(await diary.count(),1,cell+': the diary stays open');await p.waitForTimeout(600);
  await press(diary.locator('.tab-button[data-tab=diapers]'));const note=diary.locator('#diapersNotes');
  await note.focus();await p.keyboard.type('a');await press(note,0);await p.keyboard.type('b');assert.match(await note.inputValue(),held?/^a {2,}b$/:/^a b$/,cell+': a note takes spaces');
  await press(diary.locator('#addDiapersBtn'));assert.equal(await saves(),'add_entries',cell+': Add');
  await p.waitForTimeout(1200);await press(diary.locator('[data-baby-undo-v544] button').first());assert.equal(await saves(),'delete_entry',cell+': Undo');
  await p.waitForTimeout(1200);await press(diary.locator('#exportBtn'));await p.waitForTimeout(600);const box=p.locator('[data-export] input[type=checkbox]').first(),before=await box.isChecked();assert.equal(await box.isEnabled(),true);
  await press(box);assert.equal(await box.isChecked(),!before,cell+': a box');await press(p.locator('[data-export]').getByRole('button',{name:'Cancel'}));assert.equal(await box.count(),0,cell+': Cancel');assert.equal(await diary.count(),1);
  await p.waitForTimeout(700);await press(diary.locator('[data-baby-close]'));assert.equal(await diary.count(),0,cell+': Close diary');
  await p.waitForTimeout(700);await press(p.locator('[data-baby-open]'));assert.equal(await diary.count(),1,cell+': opens again');await p.waitForTimeout(700);await press(diary.locator('[data-baby-close]'));
  // The window for adding the card is offered only on a dashboard, not in the diary.
  await p.evaluate(()=>{const old=document.querySelector('ha-baby-tracker'),card=document.createElement('ha-baby-tracker');old.after(card);card.setConfig({type:'custom:ha-baby-tracker',show_help:false,show_support:false});card.hass=old.hass||old._hass;old.remove();});await p.waitForTimeout(600);
  await press(p.locator('[data-baby-dashboard-add]'));const place=p.locator('[data-ha-tools-placement]');assert.equal(await place.count(),1,cell+': the window stays open');
  await p.waitForTimeout(700);await press(place.getByRole('button',{name:'Cancel'}));assert.equal(await place.count(),0,cell+': Cancel there');await p.close();
 }}finally{await browser.close();}
});

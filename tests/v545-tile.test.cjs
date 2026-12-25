"use strict";
// Small cards after the review of d371c9a: the 56 px Tile in a real browser, the
// feedings of the breastfeeding timer, and a failure that the timer overtook.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {join}=require('node:path');
const {open,wait}=require('./helpers/live-card.cjs');
let chromium;try{({chromium}=require(process.env.BT_PLAYWRIGHT_CORE||'playwright-core'));}catch(_){}
const executablePath=process.env.BT_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
// In CI a missing browser fails these tests instead of skipping them.
const skip=!process.env.CI&&!(chromium&&fs.existsSync(executablePath));
const source=fs.readFileSync(join(__dirname,'../custom_components/ha_baby_tracker/www/ha-baby-tracker.js'),'utf8');

// The row of a Sections grid: 56 px, clipped, as ha-card draws it there.
function page({lang,width,variant='tile'}) {
 customElements.define('ha-card',class extends HTMLElement{});
 const style=document.createElement('style');style.textContent='body{margin:0;font-family:Roboto,Arial,sans-serif}';document.head.append(style);
 const on={visible:true,read:true,execute:true},features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,on]));
 const store={},rows=c=>store[c]||=[];window.refuse=false;
 const connection=Object.assign(new EventTarget(),{connected:true,socket:{readyState:1},subscribeMessage:async()=>()=>{}});
 const callWS=async r=>{const name=r.type.split('/')[1];
  if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};
  if(name==='list_children')return {version:'5.4.5',children:[{entry_id:'a',name:'Ala',date_of_birth:'2026-10-01',capabilities:{revision:0,can_manage:false,features}}]};
  if(name==='get_data')return {entry_id:'a',category:r.category,data:structuredClone(rows(r.category)),running_timers:{sleep:null,bf:null}};
  if(window.refuse)throw Object.assign(Error('no'),{code:'unknown_error'});
  if(name==='add_entries')return {entry_id:'a',entries:r.entries.map(x=>{rows(x.category).push(x.entry);return x;})};
  throw Object.assign(Error('no'),{code:'unknown_command'});};
 const hass={states:{},themes:{},config:{time_zone:'UTC',components:['ha_baby_tracker']},language:lang,locale:{language:lang,time_format:'24'},user:{id:'p',is_admin:false,is_active:true},connection,callWS};
 const card=document.createElement('ha-baby-tracker');card.style.width=width+'px';document.body.append(card);card.setConfig({variant,show_help:false,show_support:false});card.hass=hass;
 const clip=document.createElement('style');clip.textContent='ha-card{display:block;height:56px;overflow:hidden;border:1px solid #ccc;border-radius:12px}';
 window.clip=()=>card.shadowRoot.querySelector('style').after(clip);
}

// What a person sees of the open message: the box, its one text and the Undo.
function seen() {
 const root=document.querySelector('ha-baby-tracker').shadowRoot,card=root.querySelector('ha-card').getBoundingClientRect(),box=root.querySelector('[data-baby-toast]');
 const inside=(a,b)=>a.top>=b.top-.5&&a.bottom<=b.bottom+.5&&a.left>=b.left-.5&&a.right<=b.right+.5;
 const texts=[...box.querySelectorAll('[data-baby-toast-note],[data-baby-toast-text]')].filter(n=>n.textContent&&n.getBoundingClientRect().width>2);
 const undo=box.querySelector('[data-baby-undo]'),u=undo.getBoundingClientRect();
 const lines=node=>{const range=document.createRange();range.selectNodeContents(node);return new Set([...range.getClientRects()].map(r=>Math.round(r.top))).size;};
 return {open:box.hasAttribute('data-open'),texts:texts.length,full:texts[0]?.textContent,head:texts[0]?.firstChild.textContent,
  textFits:texts.every(n=>n.scrollHeight<=n.clientHeight&&n.scrollWidth<=n.clientWidth&&inside(n.getBoundingClientRect(),card)),
  undo:undo.hidden?null:{inside:inside(u,card),lines:lines(undo),label:undo.getAttribute('aria-label'),beside:texts[0]?u.left>=texts[0].getBoundingClientRect().right:false},
  boxFits:inside(box.getBoundingClientRect(),card)&&box.scrollHeight<=box.clientHeight&&box.scrollWidth<=box.clientWidth};
}

for(const lang of ['pl','en'])for(const width of [168,245,300])test(`tile ${width} px, ${lang}: a message or the entry and Undo stand in one row, nothing is cut`,{skip:skip&&'needs playwright-core and Chrome',timeout:90000},async()=>{
 const browser=await chromium.launch({headless:true,executablePath});
 try{const p=await browser.newPage({viewport:{width:400,height:300}});await p.route('http://card.test/**',r=>r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body></body>'}));
  await p.goto('http://card.test/lovelace/one');await p.addScriptTag({content:source});await p.evaluate(page,{lang,width});await p.waitForTimeout(500);await p.evaluate(()=>window.clip());
  const card=()=>'document.querySelector("ha-baby-tracker")';
  const check=async(what,undo)=>{await p.waitForTimeout(150);if(process.env.BT_SHOTS)await p.screenshot({path:join(process.env.BT_SHOTS,`tile-${lang}-${width}-${what}.png`),clip:{x:0,y:0,width,height:60}});
   const s=await p.evaluate(seen),at=what+' '+JSON.stringify(s);assert.ok(s.open,at);assert.equal(s.texts,1,'one text: '+at);assert.ok(s.textFits,'text whole: '+at);assert.ok(s.boxFits,'box: '+at);
   if(undo){assert.ok(s.undo?.inside&&s.undo.beside,'Undo beside: '+at);assert.equal(s.undo.lines,1,'Undo on one line: '+at);}else assert.equal(s.undo,null,at);return s;};
  // A timer that does not start, with no Undo offered.
  await p.evaluate(`window.refuse=true;${card()}._quickBreastV54('left')`);await check('refused',false);
  await p.evaluate(`${card()}._backendConnectionNotice()`);await check('offline',false);
  await p.evaluate(`window.refuse=false;${card()}._quickDiaperV54('wet')`);const saved=await check('saved',true);assert.ok(saved.undo.label.includes(saved.full),saved.undo.label);
  // Over the offered Undo only the failure shows; the entry stays in the name of the button.
  await p.waitForTimeout(1200);await p.evaluate(`window.refuse=true;${card()}._quickDiaperV54('dirty')`);const failed=await check('failed',true);
  assert.match(failed.full,lang==='pl'?/^Nie potwierdzono zapisu\./:/^Save was not confirmed\./);assert.equal(failed.undo.label,saved.undo.label);
  await p.evaluate(`${card()}._quickBreastV54('left')`);await check('timer-refused',true);
  // Somebody else changed the entry: it is not undone, and the part the Tile shows says that.
  await p.waitForTimeout(1200);await p.evaluate(`window.refuse=false;${card()}._quickDiaperV54('wet')`);await check('saved-again',true);
  await p.waitForTimeout(1200);await p.evaluate(`const data=${card()}.diapersData;data.set('a',data.get('a').map(row=>({...row,notes:'x'})));${card()}.shadowRoot.querySelector('[data-baby-undo]').click()`);
  const kept=await check('changed',false);assert.match(kept.head,lang==='pl'?/^Nie cofnięto:.*zmieniono/:/^Not undone:.*changed/,kept.full);
 }finally{await browser.close();}
});

async function small(t,variant) {
 const f=await open(t,{cfg:[{variant}]}),{card,server}=f,timers={sleep:null,bf:null},s={f,card,server,timers,lose:false};
 server.write=r=>{const at=f.w.Date.now();
  if(s.lose==='before')throw 3;
  if(r.type.endsWith('timer_start')){timers[r.kind]={startTime:at,side:r.side};if(s.lose)throw 3;return {entry_id:r.entry_id,timer:timers[r.kind]};}
  if(r.type.endsWith('timer_stop')){const category=r.kind==='bf'?'bf_sessions':'sleep',entry={id:'t'+server.store[category].length,side:timers[r.kind].side,duration:60,timestamp:at};server.store[category].push(entry);timers[r.kind]=null;if(s.lose)throw 3;return {entry_id:r.entry_id,category,entry};}
  server.store[r.entries[0].category].push(...r.entries.map(x=>x.entry));return {entry_id:r.entry_id,entries:r.entries};};
 const read=card.hass.callWS;card.hass={...f.hass,callWS:async r=>{const reply=await read(r);return r.type.endsWith('get_data')?{...reply,running_timers:structuredClone(timers)}:reply;}};
 await wait();
 s.q=sel=>card.shadowRoot.querySelector(sel);s.said=()=>[s.q('[data-baby-toast-note]').textContent,s.q('[data-baby-toast-text]').textContent].join('|');
 s.reread=async()=>{await card._loadBackendData();await wait();};
 return s;
}

for(const variant of ['compact','tile']) {
 test(`${variant}: a feeding stopped on the timer is the last feeding, as it is counted today`,async t=>{
  const s=await small(t,variant),{f,card}=s;await card.toggleBreastfeedingTimer('left');await wait();await f.advance(60000);await card.toggleBreastfeedingTimer('left');await wait();
  assert.equal(f.server.store.bf_sessions.length,1);card._updateSmallFactsV53();
  if(variant==='tile'){assert.match(s.q('[data-baby-fact="feeding"]').textContent,/^\d\d:01 · Breast$/);assert.equal(s.q('[data-baby-fact="feeding-short"]').textContent,'0 min');}
  else{assert.match(s.q('[data-baby-fact="feeding"]').textContent,/^\d\d:01 · Breast$/);assert.match(s.q('[data-baby-fact="today"]').textContent,/1\u00a0feed\u00a0/);}
  // A breastfeed of the lactation diary counts too; a pumping does not.
  f.server.store.lactation.push({id:'l1',type:'breastfeed',side:'left',amount:0,ts:f.w.Date.now()+1000},{id:'l2',type:'pump',amount:'50 ml',ts:f.w.Date.now()+2000});await s.reread();
  assert.match(s.q('[data-baby-fact="feeding"]').textContent,/^\d\d:01 · Breast$/);
 });

 for(const [kind,side] of [['bf','left'],['sleep']]) {
  if(variant==='tile'&&kind==='sleep')continue;
  test(`${variant}: the failure of a ${kind} timer goes once the timer changed after all`,async t=>{
   const s=await small(t,variant),{card}=s,tap=()=>kind==='bf'?card._quickBreastV54(side):card._quickSleepV54();
   for(const step of ['start','stop']){
    await s.f.advance(3000);s.lose=true;await tap();await wait();await s.reread();
    assert.equal(!!s.timers[kind],step==='start');assert.doesNotMatch(s.said(),/not confirmed/,step);
    card._lastSmallStructureV53=null;card.renderCard();await wait();assert.doesNotMatch(s.said(),/not confirmed/,step+' after a redraw');
   }
   // Nothing changed: the failure stays.
   await s.f.advance(3000);s.lose='before';await tap();await wait();await s.reread();assert.match(s.said(),/not confirmed/);
   // The next try that works takes it away.
   await s.f.advance(3000);s.lose=false;await tap();await wait();assert.doesNotMatch(s.said(),/not confirmed/);
  });
 }

 test(`${variant}: a success said beside an Undo is not stored as a failure, an expired message hides nothing later`,async t=>{
  const s=await small(t,variant),{f,card}=s,redraw=async()=>{card._lastSmallStructureV53=null;card.renderCard();await wait();};
  const kept=[],said=Object.getPrototypeOf(card)._saidV545;card._saidV545=function(...args){kept.push(args);return said.apply(this,args);};
  await card._quickDiaperV54('wet');await wait();await f.advance(2000);await card._quickBreastV54('left');await wait();
  assert.match(s.said(),/running: left breast\|Saved: diaper wet/);assert.equal(!!kept.at(-1)[2],false,'a success');
  await redraw();assert.match(s.said(),/running: left breast\|Saved: diaper wet/);
  // A failure beside the Undo, and its 30 s pass: the next message still comes back.
  await f.advance(2000);s.lose='before';await card._quickDiaperV54('dirty');await wait();assert.match(s.said(),/not confirmed/);assert.equal(!!kept.at(-1)[2],true,'a failure');
  await f.advance(31000);card._showQuickToastV54('A later message.');await redraw();assert.match(s.said(),/A later message/);
 });
}

test('the facts of a small card are not read again on every redraw of a large diary',async t=>{
 for(const variant of ['compact','tile']){
  const f=await open(t,{cfg:[{variant}]}),{card,server}=f,start=Date.parse('2026-12-23T09:00:00Z');
  for(const [category,type] of [['feeding','bottle'],['diapers','wet'],['bf_sessions'],['lactation','breastfeed'],['sleep'],['growth','weight']])
   server.store[category]=Array.from({length:1500},(_,i)=>({id:category+i,type,side:'left',duration:5,timestamp:start-(1500-i)*60000}));
  await card._loadBackendData();await wait();
  const work={instants:0,models:0},proto=Object.getPrototypeOf(card);
  for(const [name,key] of [['_historyInstant','instants'],['_rhythmModelV53','models']])card[name]=function(...args){work[key]++;return proto[name].apply(this,args);};
  for(let i=0;i<50;i++)card._updateSmallFactsV53();
  assert.equal(work.models,0,variant);assert.ok(work.instants<=50*3,variant+' '+work.instants);
  // A minute later the diary is read once more.
  await f.advance(61000);work.models=0;for(let i=0;i<50;i++)card._updateSmallFactsV53();assert.ok(work.models<=1,variant+' '+work.models);
  assert.match(card.shadowRoot.querySelector('[data-baby-fact="feeding"]').textContent,/^\d\d:59/);
 }
});

// Compact: over the offered Undo both the message and the entry are read without scrolling the box.
function both() {
 const box=document.querySelector('ha-baby-tracker').shadowRoot.querySelector('[data-baby-toast]'),b=box.getBoundingClientRect();
 const whole=node=>{const range=document.createRange();range.selectNodeContents(node.firstChild);return [...range.getClientRects()].every(r=>r.top>=b.top-.5&&r.bottom<=b.bottom+.5);};
 const note=box.querySelector('[data-baby-toast-note]'),text=box.querySelector('[data-baby-toast-text]');
 return {note:note.textContent,text:text.textContent,whole:[note,text].every(whole),scroll:[box.scrollHeight,box.clientHeight]};
}

for(const lang of ['pl','en'])for(const width of [168,245,360])test(`compact ${width} px, ${lang}: a failure over the Undo leaves the saved entry whole`,{skip:skip&&'needs playwright-core and Chrome',timeout:90000},async()=>{
 const browser=await chromium.launch({headless:true,executablePath});
 try{const p=await browser.newPage({viewport:{width:400,height:500}});await p.route('http://card.test/**',r=>r.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body></body>'}));
  await p.goto('http://card.test/lovelace/one');await p.addScriptTag({content:source});await p.evaluate(page,{lang,width,variant:'compact'});await p.waitForTimeout(500);
  const card='document.querySelector("ha-baby-tracker")';
  await p.evaluate(`${card}._quickDiaperV54('wet')`);
  const check=async(what,run)=>{await p.waitForTimeout(1200);await p.evaluate(run);await p.waitForTimeout(150);
   if(process.env.BT_SHOTS)await p.screenshot({path:join(process.env.BT_SHOTS,`compact-${lang}-${width}-${what}.png`),clip:{x:0,y:0,width,height:300}});
   const s=await p.evaluate(both),at=what+' '+JSON.stringify(s);assert.ok(s.note&&s.text,at);assert.ok(s.whole&&s.scroll[0]<=s.scroll[1],'nothing below the box: '+at);};
  await check('failed',`window.refuse=true;${card}._quickDiaperV54('dirty')`);
  await check('timer-refused',`${card}._quickBreastV54('left')`);
  await check('offline',`${card}._backendConnectionNotice()`);
 }finally{await browser.close();}
});

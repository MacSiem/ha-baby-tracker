"use strict";
// Compact and Tile: a message stands beside the Undo of the entry saved before, and
// no number is parted from its unit.
const {test}=require('node:test');const assert=require('node:assert/strict');
const {open,wait}=require('./helpers/live-card.cjs');

async function start(t,variant,lang='en') {
 const f=await open(t,{cfg:[{variant}]}),{card,server}=f,s={f,card,answer:null};
 server.write=r=>{if(s.answer==='refuse')throw Object.assign(Error('no'),{code:'unknown_error'});if(r.type.endsWith('delete_entry')){const i=server.store[r.category].findIndex(x=>x.id===r.record_id);if(i>=0)server.store[r.category].splice(i,1);return {deleted:i>=0};}
  const done={entry_id:r.entry_id,entries:r.entries.map(({category,entry})=>{server.store[category].push({...entry});return {category,entry:{...entry}};})};return s.answer?s.answer.then(()=>done):done;};
 if(lang!=='en'){card.hass={...f.hass,language:lang,locale:{language:lang,time_format:'24'}};await wait();}
 s.q=sel=>card.shadowRoot.querySelector(sel);
 s.diaper=async(type='wet')=>{s.q('[data-baby-quick="diapers"]').click();await wait();s.q(`[data-baby-quick-choice="${type}"]`).click();await wait();};
 s.row=()=>s.q('[data-baby-toast-text]').textContent;s.note=()=>s.q('[data-baby-toast-note]')?.textContent;s.undo=()=>s.q('[data-baby-undo]:not([hidden])');
 s.redraw=async()=>{card._lastSmallStructureV53=null;card.renderCard();await wait();};
 return s;
}

for(const variant of ['compact','tile']) {
 test(`${variant}: a refused save says so beside the Undo of the entry before`,async t=>{
  const s=await start(t,variant),{f,card}=s,quick=()=>card._quickDiaperV54('dirty');
  await card._quickDiaperV54('wet');await wait();assert.match(s.row(),/Saved: diaper wet/);assert.ok(s.undo());
  await f.advance(2000);s.answer='refuse';await quick();await wait();
  assert.match(s.note(),/not confirmed/);assert.match(s.row(),/Saved: diaper wet/);assert.ok(s.undo(),'the Undo stays');assert.ok(s.q('[data-baby-toast][data-open]'));
  await s.redraw();assert.match(s.note(),/not confirmed/,'after a redraw');assert.match(s.row(),/Saved: diaper wet/);assert.ok(s.undo());
  await f.advance(2000);s.answer=null;s.undo().click();await wait();assert.equal(f.server.store.diapers.length,0);assert.match(s.row(),/Entry undone/);assert.match(s.note(),/not confirmed/,'the failure stays through Undo');
  await s.redraw();assert.match(s.row(),/Entry undone/);assert.match(s.note(),/not confirmed/);
  await f.advance(31000);assert.equal(s.note(),'');assert.equal(s.q('[data-baby-toast][data-open]'),null);
 });

 // Tile has no diaper button.
 if(variant==='compact')test(`${variant}: the choice keeps the Undo, the next save takes the message away`,async t=>{
  const s=await start(t,variant),{f}=s;
  await s.diaper();await f.advance(2000);s.answer='refuse';await s.diaper('dirty');
  assert.match(s.note(),/not confirmed/);assert.ok(s.undo());
  await f.advance(2000);let release;s.answer=new Promise(r=>{release=r;});await s.diaper('dirty');assert.equal(s.note(),'','a new try');assert.ok(s.undo());
  await f.advance(2000);await s.diaper('both');assert.match(s.note(),/still being saved/);assert.match(s.row(),/Saved: diaper wet/);assert.ok(s.undo());
  s.answer=null;release();await wait();assert.equal(s.note(),'');assert.match(s.row(),/Saved: diaper dirty/);
 });

 test(`${variant}: the message outlasts the time of the Undo, which goes by itself`,async t=>{
  const s=await start(t,variant),{f,card}=s;await card._quickDiaperV54('wet');await wait();
  await f.advance(20000);s.answer='refuse';await card._quickDiaperV54('dirty');await wait();
  await f.advance(11000);assert.equal(s.undo(),null);assert.equal(s.row(),'');assert.match(s.note(),/not confirmed/);assert.ok(s.q('[data-baby-toast][data-open]'));
  await f.advance(20000);assert.equal(s.q('[data-baby-toast][data-open]'),null);
 });
}

test('a number is not parted from its unit, a label stays whole',async t=>{
 for(const [lang,today] of [['pl',/^Zapisane\u00a0dziś: 1\u00a0karmienie\u00a0·\u00a00\u00a0h$/],['en',/^Saved\u00a0today: 1\u00a0feed\u00a0·\u00a00\u00a0h$/]]){
  const s=await start(t,'compact',lang),{f}=s;f.server.store.feeding.push({id:'f1',type:'bottle',amount:'120',time:'09:00',timestamp:Date.parse('2026-12-23T09:00:00Z')});await s.card._loadBackendData();await wait();
  assert.match(s.q('[data-baby-fact="today"]').textContent,today);assert.match(s.q('[data-baby-fact="feeding"]').textContent,/120\u00a0ml$/);
 }
});

test('without the right to read, the card does not say that records can be viewed, and says it once in a frame',async t=>{
 for(const [lang,read,view] of [['en','No permission to read this part of the data.',/You can view records/],['pl','Brak uprawnień do odczytu tej części danych.',/Możesz przeglądać wpisy/]]){
  const f=await open(t,{before:server=>{for(const k of ['feeding','lactation','diapers','sleep','growth'])server.features[k]={visible:true,read:false,execute:false};}});
  f.card.hass={...f.hass,language:lang,locale:{language:lang,time_format:'24'}};await wait();
  const root=f.card.shadowRoot,locked=[...root.querySelectorAll('.baby-locked[role="note"]')];
  assert.ok(locked.length);for(const note of locked)assert.doesNotMatch(note.textContent,view);
  for(const frame of root.querySelectorAll('#feeding-tab .section-block, #sleep-tab .section-block')){assert.equal(frame.textContent.split(read).length-1,1,lang+' '+frame.textContent);assert.ok(frame.querySelector('[class$="timer-display"] [data-baby-noread]'),'in the timer box, which is not left empty');}
  // With the right to read, the old words stay.
  const g=await open(t,{before:server=>{server.features.feeding={visible:true,read:true,execute:false};}});
  assert.match(g.card.shadowRoot.querySelector('#feeding-tab .baby-locked').textContent,/You can view records/);
 }
});

"use strict";
// Every way a save can end, in every place the card can be by then, for every
// form and for the quick buttons. One rule for all of them: what the user wanted
// is in the diary once, or its text is still in the form.
const {test}=require('node:test');const assert=require('node:assert/strict');
const {open,wait}=require('./helpers/live-card.cjs');

const FORMS={
 feeding:{button:'addFeedingBtn',fill:{feedingAmount:'15 min',feedingNotes:'sent'},text:'feedingNotes',more:'sent and more',records:2},
 lactation:{button:'addLactationBtn',fill:{lactationType:'breastfeed',lactationDuration:'12',lactationNotes:'sent'},text:'lactationNotes',more:'sent and more',records:2},
 diapers:{button:'addDiapersBtn',fill:{diapersType:'dirty',diapersNotes:'sent'},text:'diapersNotes',more:'sent and more',records:1},
 sleep:{button:'addSleepBtn',fill:{sleepFromTime:'2026-12-23T01:00',sleepToTime:'2026-12-23T03:00'},text:'sleepToTime',more:'2026-12-23T04:00',records:1},
 growth:{button:'addGrowthBtn',fill:{growthValue:'4.5'},text:'growthValue',more:'4.6',records:1},
};
const error=code=>Object.assign(Error(String(code)),{code});
// saved: whether Home Assistant stored it; then how the card hears about it.
const ENDS={
 'saved':{saved:true,end:s=>s.resolve()},
 'refused':{saved:false,end:s=>s.reject(error('unauthorized'))},
 'disk error, not saved':{saved:false,end:s=>s.reject(error('invalid_payload'))},
 'disk error reported after saving':{saved:true,end:s=>s.reject(error('invalid_payload'))},
 'no reply, saved':{saved:true,end:s=>s.f.advance(31000)},
 'no reply, not saved':{saved:false,end:s=>s.f.advance(31000)},
 'late reply':{saved:true,read:false,end:async s=>{await s.f.advance(31000);s.server.blind=false;s.resolve();}},
 'connection lost after saving':{saved:true,end:async s=>{s.f.drop();s.reject(3);await wait();s.f.reconnect();}},
 'connection lost before saving':{saved:false,end:async s=>{s.f.drop();s.reject(3);await wait();s.f.reconnect();}},
 'restart after saving':{saved:true,end:s=>s.restart()},
 'restart before saving':{saved:false,end:s=>s.restart()},
};
const PLACES=['stays','leaves and returns','rebuilt card','second card','switched child','another user','typed meanwhile'];

async function start(t,cfg=[{},{title:'Second'}],kids=['a','b']) {
 const f=await open(t,{cards:cfg.length,cfg,kids}),server=f.server,sent=[];server.kept={a:[],b:[]};server.blind=false;
 const ask=f.hass.callWS;
 // Like the integration: one record per id; the same id with other content is refused.
 const add=r=>r.entries.map(({category,entry})=>{
  const old=server.kept[r.entry_id].find(x=>x.category===category&&x.entry.id&&x.entry.id===entry.id);
  if(old){if(Object.entries(entry).some(([k,v])=>old.entry[k]!==v))throw error('id_in_use');return {category,entry:{...old.entry},existing:true};}
  const item={category,entry:{...entry,id:entry.id||'s'+Math.random()}};server.kept[r.entry_id].push(item);return structuredClone(item);});
 f.hass.callWS=async r=>{
  if(r.type.endsWith('/get_data')){const reply=await ask(r);reply.data=server.blind?[]:server.kept[r.entry_id].filter(x=>x.category===r.category).map(x=>({...x.entry}));return reply;}
  if(!r.type.endsWith('/add_entries')&&!r.type.endsWith('/add_entry'))return ask(r);
  if(r.entry)r={...r,entries:[{category:r.category,entry:r.entry}]};
  const s={r,f,server,add:()=>add(r)};sent.push(s);
  const reply=new Promise((resolve,reject)=>{s.resolve=()=>resolve({entry_id:r.entry_id,entries:s.reply,entry:s.reply?.[0].entry});s.reject=reject;});
  s.restart=async()=>{server.registered=false;f.drop();s.reject(3);await wait();f.reconnect();await f.advance(4000);server.registered=true;f.drop();f.reconnect();await f.advance(6000);};
  if(server.normal){try{s.reply=s.add();s.resolve();}catch(e){s.reject(e);}}
  return reply;};
 return {f,server,sent};
}
// One page per cell, closed with it: hundreds of open pages do not fit in memory.
const page=()=>{const after=[];return {after:fn=>after.push(fn),close:()=>after.splice(0).forEach(fn=>fn())};};
const at=(card,id)=>card.shadowRoot.getElementById(id);

for(const [name,form] of Object.entries(FORMS))test(`${name}: every end of a save in every place`,async()=>{
 for(const [how,end] of Object.entries(ENDS))for(const place of PLACES){
  const cell=`${name} / ${how} / ${place}`,t=page(),{f,server,sent}=await start(t);let card=f.card;const other=f.cards[1];
  card.selectedTab=name;card.renderCard();for(const [id,value] of Object.entries(form.fill))at(card,id).value=value;
  at(card,form.button).click();at(card,form.button).click();await wait();assert.equal(sent.length,1,cell+': one request for two taps');
  const [first]=sent;if(end.saved)first.reply=first.add();if(end.read===false)server.blind=true;
  if(place==='leaves and returns'||place==='rebuilt card'){card.remove();await wait();}
  if(place==='second card')at(other,form.text).value=form.more;
  if(place==='switched child')card._selectBaby(1);
  if(place==='another user')card.hass={...f.hass,user:{id:'other',is_admin:false,is_active:true}};
  if(place==='typed meanwhile')at(card,form.text).value=form.more;
  await wait();
  if(place==='switched child'||place==='another user')assert.notEqual(at(card,form.text).value,form.fill[form.text],cell+': not shown there');
  // Half of the ends come after the return, so that both orders are covered.
  const early=/no reply|late|restart/.test(how);if(early)await end.end(first);await wait();
  if(place==='leaves and returns')f.w.document.body.append(card);
  if(place==='rebuilt card'){card=f.w.document.createElement('ha-baby-tracker');f.w.document.body.append(card);card.setConfig({show_help:false,show_support:false});card.hass=f.hass;t.after(()=>card.remove());}
  await wait();if(!early)await end.end(first);await wait();
  if(place==='switched child')card._selectBaby(0);
  if(place==='another user')card.hass=f.hass;
  server.blind=false;await wait();await f.advance(6000);
  const text=()=>at(card,form.text).value,count=()=>server.kept.a.length;
  if(place==='typed meanwhile')assert.equal(text(),form.more,cell+': the new text stays');
  else if(end.saved)assert.notEqual(text(),form.fill[form.text],cell+': a saved text is not offered again');
  else assert.equal(text(),form.fill[form.text],cell+': the text is still there');
  if(place==='second card')assert.equal(at(other,form.text).value,form.more,cell+': the other card keeps its text');
  assert.equal(count(),end.saved?form.records:0,cell);
  // The next tap works, however the first one ended.
  server.normal=true;
  if(place==='typed meanwhile'||!end.saved){
   // Fields that were sent and not changed are empty now; the user fills them in again.
   for(const [id,value] of Object.entries(form.fill))if(id!==form.text)at(card,id).value=value;
   at(card,form.button).click();await wait();
   assert.equal(count(),(place==='typed meanwhile'&&end.saved?2:1)*form.records,cell+': saved once');
   assert.notEqual(text(),form.fill[form.text],cell+': cleared after the save');
  }
  const ids=server.kept.a.map(x=>x.category+x.entry.id);assert.equal(new Set(ids).size,ids.length,cell);assert.equal(server.kept.b.length,0,cell);
  t.close();
 }
});

for(const variant of ['compact','tile'])test(`${variant}: every end of a quick save in every place`,async()=>{
 for(const [how,end] of Object.entries(ENDS))for(const place of ['stays','leaves and returns','second card','switched child']){
  const cell=`${variant} / ${how} / ${place}`,t=page(),{f,server,sent}=await start(t,[{variant},{variant:variant==='tile'?'compact':'tile'}]);let card=f.card;
  card._quickDiaperV54('wet');card._quickDiaperV54('wet');await wait();assert.equal(sent.length,1,cell+': one request for two taps');
  const [first]=sent;if(end.saved)first.reply=first.add();if(end.read===false)server.blind=true;
  if(place==='leaves and returns'){card.remove();await wait();}
  if(place==='switched child')card._selectBaby(1);
  await end.end(first);await wait();
  if(place==='leaves and returns')f.w.document.body.append(card);
  if(place==='switched child')card._selectBaby(0);
  if(place==='second card'){card=f.cards[1];if(end.saved)for(const tell of [...server.live])tell({data:{entry_id:'a',category:'diapers'}});}
  server.blind=false;await wait();await f.advance(6000);
  assert.equal(server.kept.a.length,end.saved?1:0,cell);assert.equal((card.diapersData.get('a')||[]).length,end.saved?1:0,cell+': facts');
  server.normal=true;
  if(!end.saved){card._quickDiaperV54('wet');await wait();assert.equal(server.kept.a.length,1,cell+': saved once');}
  t.close();
 }
});

test('a person who may add but not read repeats an unconfirmed save without a second record',async t=>{
 for(const quick of [false,true]){
  const {f,server,sent}=await start(t,[quick?{variant:'compact'}:{}]);server.features.diapers.read=false;await f.notice();
  const save=()=>quick?f.card._quickDiaperV54('wet'):at(f.card,'addDiapersBtn').click();
  if(!quick)at(f.card,'diapersNotes').value='sent';
  save();await wait();sent[0].add();sent[0].reject(3);await wait();
  if(!quick)assert.equal(at(f.card,'diapersNotes').value,'sent');
  server.normal=true;save();await wait();assert.equal(server.kept.a.length,1);assert.equal(sent[1].r.entries[0].entry.id,sent[0].r.entries[0].entry.id);
  if(!quick)assert.equal(at(f.card,'diapersNotes').value,'');
  save();await wait();assert.equal(server.kept.a.length,2,'the next one is a new record');
 }
});

test('a record changed by somebody else is not written over and the text stays; one deleted meanwhile is saved again',async t=>{
 const {f,server,sent}=await start(t,[{}]);server.features.diapers.read=false;await f.notice();const save=async()=>{at(f.card,'addDiapersBtn').click();await wait();};
 at(f.card,'diapersNotes').value='sent';await save();sent[0].add();sent[0].reject(3);await wait();
 server.kept.a[0].entry.notes='changed elsewhere';server.normal=true;await save();
 assert.equal(server.kept.a.length,1);assert.equal(at(f.card,'diapersNotes').value,'sent');
 await save();assert.deepEqual(server.kept.a.map(x=>x.entry.notes),['changed elsewhere','sent']);assert.equal(at(f.card,'diapersNotes').value,'');
 server.normal=false;at(f.card,'diapersNotes').value='again';await save();sent.at(-1).add();sent.at(-1).reject(3);await wait();
 server.kept.a.pop();server.normal=true;await save();assert.equal(server.kept.a.at(-1).entry.notes,'again');assert.equal(server.kept.a.length,3);
});

test('two different texts typed for one child on two cards of one page are both kept',async t=>{
 const {f,server,sent}=await start(t,[{}]);at(f.card,'diapersNotes').value='first';at(f.card,'addDiapersBtn').click();await wait();
 f.card.remove();await wait();const card=f.w.document.createElement('ha-baby-tracker');f.w.document.body.append(card);card.setConfig({show_help:false,show_support:false});card.hass=f.hass;t.after(()=>card.remove());await wait();
 assert.equal(at(card,'diapersNotes').value,'first');at(card,'diapersNotes').value='second';at(card,'growthValue').value='5';
 await f.advance(31000);assert.equal(at(card,'diapersNotes').value,'second');
 server.normal=true;at(card,'addDiapersBtn').click();await wait();sent[0].reply=sent[0].add();sent[0].resolve();await wait();
 assert.deepEqual(server.kept.a.map(x=>x.entry.notes).sort(),['first','second']);assert.equal(at(card,'growthValue').value,'5');
});

test('timers and undo without a reply are free again after 30 seconds',async t=>{
 const {f}=await start(t,[{variant:'compact'}]);let calls=0;const ask=f.hass.callWS;
 f.hass.callWS=r=>/timer_|delete_/.test(r.type)?(calls++,new Promise(()=>{})):ask(r);
 f.card._changeBackendTimer('sleep','start');f.card._changeBackendTimer('sleep','start');await wait();assert.equal(calls,1);
 await f.advance(31000);f.card._changeBackendTimer('sleep','start');await wait();assert.equal(calls,2);
 const undo=()=>{f.card._quickUndoV54={entryId:'a',category:'diapers',id:'x',context:f.card._timerAuthorityV3()};return f.card._undoQuickV54();};
 undo();await f.advance(31000);undo();await wait();assert.equal(calls,4);
});

"use strict";
// Every way a save can end, in every place the card can be by then, for every
// form and for the quick buttons. One rule for all of them: what the user wanted
// is in the diary once, or its text is still in the form.
const {test}=require('node:test');const assert=require('node:assert/strict');
const {open,wait}=require('./helpers/live-card.cjs');

const FORMS={
 feeding:{button:'addFeedingBtn',fill:{feedingType:'breast',feedingTime:'07:15',feedingAmount:'15 min',feedingNotes:'sent'},text:'feedingNotes',more:'sent and more',records:2,kept:{type:'breast',time:'07:15',amount:'15 min',notes:'sent and more'}},
 bottle:{tab:'feeding',button:'addFeedingBtn',fill:{feedingType:'bottle',feedingTime:'07:15',feedingAmount:'120'},text:'feedingAmount',more:'150',records:1,kept:{type:'bottle',time:'07:15',amount:'150'}},
 lactation:{button:'addLactationBtn',fill:{lactationType:'breastfeed',lactationTime:'07:15',lactationSide:'left',lactationDuration:'12',lactationNotes:'sent'},text:'lactationNotes',more:'sent and more',records:2,kept:{type:'breastfeed',time:'07:15',side:'left',duration:12,notes:'sent and more'}},
 diapers:{button:'addDiapersBtn',fill:{diapersType:'dirty',diapersTime:'07:15',diapersNotes:'sent'},text:'diapersNotes',more:'sent and more',records:1,kept:{type:'dirty',time:'07:15',notes:'sent and more'}},
 sleep:{button:'addSleepBtn',fill:{sleepFromTime:'2026-12-23T01:00',sleepToTime:'2026-12-23T03:00'},text:'sleepToTime',more:'2026-12-23T04:00',records:1,kept:{duration:180}},
 growth:{button:'addGrowthBtn',fill:{growthType:'height',growthValue:'54.5',growthDate:'2026-12-20'},text:'growthValue',more:'55',records:1,kept:{type:'height',value:55,date:'2026-12-20'}},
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
  const cell=`${name} / ${how} / ${place}`,t=page();try{const {f,server,sent}=await start(t);let card=f.card;const other=f.cards[1];
  card.selectedTab=form.tab||name;card.renderCard();for(const [id,value] of Object.entries(form.fill))at(card,id).value=value;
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
  const note=()=>card.shadowRoot.querySelector('[data-baby-note]');
  if(place==='typed meanwhile'){
   for(const [id,value] of Object.entries({...form.fill,[form.text]:form.more}))assert.equal(at(card,id).value,value,cell+': the whole entry stays, '+id);
   assert.equal(!!note(),end.saved,cell+': says that the first one was saved');
  }
  else if(end.saved)assert.notEqual(text(),form.fill[form.text],cell+': a saved text is not offered again');
  else assert.equal(text(),form.fill[form.text],cell+': the text is still there');
  if(place==='second card')assert.equal(at(other,form.text).value,form.more,cell+': the other card keeps its text');
  assert.equal(count(),end.saved?form.records:0,cell);
  // The next tap works, however the first one ended.
  server.normal=true;
  if(place==='typed meanwhile'||!end.saved){
   at(card,form.button).click();await wait();
   assert.equal(count(),(place==='typed meanwhile'&&end.saved?2:1)*form.records,cell+': saved once');
   assert.notEqual(text(),form.fill[form.text],cell+': cleared after the save');
   if(place==='typed meanwhile'){
    const last=server.kept.a.filter(x=>x.category===(form.tab||name)).at(-1).entry;
    for(const [k,v] of Object.entries(form.kept))assert.equal(last[k],v,cell+': saved as typed, '+k);
    assert.equal(note(),null,cell+': the notice ends with the save');assert.notEqual(text(),form.more,cell);
   }
  }
  const ids=server.kept.a.map(x=>x.category+x.entry.id);assert.equal(new Set(ids).size,ids.length,cell);assert.equal(server.kept.b.length,0,cell);
  }finally{t.close();}
 }
});

for(const variant of ['compact','tile'])test(`${variant}: every end of a quick save in every place`,async()=>{
 for(const [how,end] of Object.entries(ENDS))for(const place of ['stays','leaves and returns','second card','switched child']){
  const cell=`${variant} / ${how} / ${place}`,t=page();try{const {f,server,sent}=await start(t,[{variant},{variant:variant==='tile'?'compact':'tile'}]);let card=f.card;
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
  }finally{t.close();}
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
  await f.advance(1100);save();await wait();assert.equal(server.kept.a.length,2,'the next one is a new record');
 }
});

test('a record changed by somebody else is not written over and the text stays; one deleted meanwhile is saved again',async t=>{
 const {f,server,sent}=await start(t,[{}]);server.features.diapers.read=false;await f.notice();const save=async()=>{at(f.card,'addDiapersBtn').click();await wait();};
 at(f.card,'diapersNotes').value='sent';await save();sent[0].add();sent[0].reject(3);await wait();
 server.kept.a[0].entry.notes='changed elsewhere';server.normal=true;await save();
 assert.equal(server.kept.a.length,1);assert.equal(at(f.card,'diapersNotes').value,'sent');
 assert.match(f.card.shadowRoot.textContent,/The entry was changed in the meantime\. The next save will add a new one\./);assert.doesNotMatch([...f.card.shadowRoot.querySelectorAll('[role=alert]')].at(-1)?.textContent||'',/in the meantime/);
 await save();assert.deepEqual(server.kept.a.map(x=>x.entry.notes),['changed elsewhere','sent']);assert.equal(at(f.card,'diapersNotes').value,'');
 server.normal=false;await f.advance(1100);at(f.card,'diapersNotes').value='again';await save();sent.at(-1).add();sent.at(-1).reject(3);await wait();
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

const NOTE={en:'The previous entry was saved. Undo it if you want to save the corrected one.',pl:'Poprzedni wpis został zapisany. Cofnij go, jeśli chcesz zapisać poprawiony.'};
const noteOf=(card,form='diapers')=>card.shadowRoot.querySelector(`[data-baby-note="${form}"]`);
const rebuilt=async(t,f)=>{const card=f.w.document.createElement('ha-baby-tracker');f.w.document.body.append(card);card.setConfig({show_help:false,show_support:false});card.hass=f.hass;t.after(()=>card.remove());await wait();return card;};
async function corrected(t,name='diapers'){
 const s=await start(t,[{}]),{f,server,sent}=s,form=FORMS[name];
 f.card.selectedTab=name;f.card.renderCard();for(const [id,value] of Object.entries(form.fill))at(f.card,id).value=value;
 at(f.card,form.button).click();await wait();sent[0].reply=sent[0].add();at(f.card,form.text).value=form.more;server.normal=true;return {...s,form};
}

test('the notice about a saved entry stays until it is used and undoes that entry',async t=>{
 const {f,server,sent,form}=await corrected(t,'feeding');let card=f.card,deletes=[],fail=true;
 server.write=r=>{deletes.push(r.record_id);if(fail)throw error('no');const i=server.kept.a.findIndex(x=>x.entry.id===r.record_id);return {deleted:i>=0&&!!server.kept.a.splice(i,1)};};
 sent[0].reject(3);await wait();await f.advance(6000);
 assert.equal(noteOf(card,'feeding').querySelector('span').textContent,NOTE.en);assert.equal(noteOf(card,'feeding').querySelector('button').textContent,'Undo');
 await f.advance(120000);assert.ok(noteOf(card,'feeding'),'no time limit');
 card.renderCard();assert.ok(noteOf(card,'feeding'),'a redraw');
 card.selectedTab='diapers';card.renderCard();at(card,'addDiapersBtn').click();await wait();assert.ok(noteOf(card,'feeding'),'a save of another form');server.kept.a=server.kept.a.filter(x=>x.category!=='diapers');
 card._selectBaby(1);await wait();assert.equal(noteOf(card,'feeding'),null,'not at another child');card._selectBaby(0);await wait();assert.ok(noteOf(card,'feeding'),'back at the child');
 card.hass={...f.hass,user:{id:'other',is_admin:false,is_active:true}};await wait();assert.equal(noteOf(card,'feeding'),null,'not for another user');card.hass=f.hass;await wait();assert.ok(noteOf(card,'feeding'));
 card.remove();await wait();card=await rebuilt(t,f);assert.ok(noteOf(card,'feeding'),'a rebuilt card');assert.equal(at(card,form.text).value,form.more);assert.equal(at(card,'feedingAmount').value,'15 min');
 noteOf(card,'feeding').querySelector('button').click();await wait();assert.ok(noteOf(card,'feeding'),'a failed undo can be repeated');assert.equal(server.kept.a.length,2);
 fail=false;deletes=[];noteOf(card,'feeding').querySelector('button').click();await wait();
 assert.equal(noteOf(card,'feeding'),null);assert.equal(server.kept.a.length,0);assert.deepEqual(deletes.sort(),[...sent[0].r.entries].map(x=>x.entry.id).sort());assert.equal(at(card,form.text).value,form.more);
 at(card,form.button).click();await wait();assert.equal(server.kept.a.length,2);assert.equal(server.kept.a.find(x=>x.category==='feeding').entry.notes,form.more);
});

test('the notice can be closed, is in Polish too and is not shown on an empty form',async t=>{
 const {f,sent,form}=await corrected(t);f.card.hass=Object.assign(f.hass,{language:'pl',locale:{language:'pl'}});f.card._lang='pl';sent[0].resolve();await wait();
 const box=noteOf(f.card);assert.equal(box.querySelector('span').textContent,NOTE.pl);assert.deepEqual([...box.querySelectorAll('button')].map(b=>b.textContent),['Cofnij','Zamknij']);
 box.querySelectorAll('button')[1].click();assert.equal(noteOf(f.card),null);f.card.renderCard();assert.equal(noteOf(f.card),null);assert.equal(at(f.card,form.text).value,form.more);
 const again=await corrected(t);again.server.blind=true;again.f.card.remove();await wait();const card=await rebuilt(t,again.f);at(card,'clearDiapersBtn').click();again.sent[0].resolve();await wait();
 assert.equal(noteOf(card),null);assert.ok(card.shadowRoot.querySelector('[data-baby-undo-v544]'));
});

test('a text corrected before another child was opened is kept whole, with the notice',async t=>{
 const {f,sent,form}=await corrected(t);f.card._selectBaby(1);await wait();sent[0].resolve();await wait();assert.equal(noteOf(f.card),null);assert.equal(at(f.card,form.text).value,'');
 f.card._selectBaby(0);await wait();for(const [id,value] of Object.entries({...form.fill,[form.text]:form.more}))assert.equal(at(f.card,id).value,value,id);
 assert.ok(noteOf(f.card));
});

test('a repeat minutes later sends the same time, also when the card was redrawn',async t=>{
 const {f,server,sent}=await start(t,[{}]);server.features.diapers.read=false;await f.notice();
 const RealDate=f.w.Date;let minutes=0;f.w.Date=class extends RealDate{constructor(...a){super(...(a.length?a:[RealDate.now()+minutes*60000]));}};f.w.Date.now=RealDate.now;
 at(f.card,'diapersTime').value='';f.card.setDefaultTimes();const time=at(f.card,'diapersTime').value;assert.ok(time);at(f.card,'addDiapersBtn').click();await wait();sent[0].add();sent[0].reject(3);await wait();
 f.card.config={...f.card.config};f.card._lastHtml=null;f.card.renderCard();minutes=5;f.card.setDefaultTimes();
 assert.equal(at(f.card,'diapersTime').value,time);server.normal=true;at(f.card,'addDiapersBtn').click();await wait();assert.equal(server.kept.a.length,1);
});

test('the second click of a double click does not save the form that was just cleared',async t=>{
 for(const [name,form] of Object.entries(FORMS)){
  const {f,server}=await start(t,[{}]);server.normal=true;f.card.selectedTab=form.tab||name;f.card.renderCard();for(const [id,value] of Object.entries(form.fill))at(f.card,id).value=value;
  const click=detail=>at(f.card,form.button).dispatchEvent(new f.w.MouseEvent('click',{bubbles:true,detail}));
  click(1);await wait();assert.equal(server.kept.a.length,form.records);for(const [id,value] of Object.entries(form.fill))at(f.card,id).value=value;click(2);await wait();assert.equal(server.kept.a.length,form.records,name);
 }
});

// Home Assistant builds the dashboard's cards again after every reconnect, before or after the answer is known.
const VIEWS={compact:{variant:'compact'},tile:{variant:'tile'},full:{}};
const told=card=>{
 const root=card.shadowRoot,small=root.querySelector('[data-baby-toast-text]'),box=root.querySelector('[data-baby-undo-v544]');
 const undo=small?root.querySelector('[data-baby-undo]:not([hidden])'):box?.querySelector('button');
 return {text:small?.textContent||box?.textContent||[...root.querySelectorAll('[role=alert]')].map(x=>x.textContent).join('|'),undo};
};
const again=async(t,f,cfg)=>{const card=f.w.document.createElement('ha-baby-tracker');f.w.document.body.append(card);card.setConfig({show_help:false,show_support:false,...cfg});card.hass=f.hass;t.after(()=>card.remove());await wait();return card;};
const press=(card,view)=>view==='full'?at(card,'addDiapersBtn').click():card._quickDiaperV54('wet');
const undoable=server=>{server.write=r=>{const i=server.kept.a.findIndex(x=>x.entry.id===r.record_id);return {deleted:i>=0&&!!server.kept.a.splice(i,1)};};};

for(const [view,cfg] of Object.entries(VIEWS))test(`${view}: a message and its Undo outlive the card that Home Assistant replaces`,async()=>{
 for(const [when,saved] of [['saved, then replaced',true],['replaced, then saved',true],['not confirmed, then replaced',false],['redrawn',true]]){
  const cell=`${view} / ${when}`,t=page();try{const {f,server,sent}=await start(t,[cfg]);let card=f.card;undoable(server);
  press(card,view);await wait();if(saved)sent[0].reply=sent[0].add();else server.blind=true;
  if(when==='replaced, then saved'){card.remove();await wait();sent[0].resolve();await wait();card=await again(t,f,cfg);}
  else{
   if(saved)sent[0].resolve();else sent[0].reject(3);await wait();assert.ok(told(card).text,cell+': first said');
   if(when==='redrawn'){card._lastHtml='';card._lastSmallStructureV53=null;card.renderCard();}
   else{card.remove();await wait();card=await again(t,f,cfg);}
  }
  assert.match(told(card).text,saved?/saved|Saved/:/not confirmed/,cell);assert.equal(!!told(card).undo,saved,cell+': Undo');
  if(!saved){server.normal=true;continue;}
  told(card).undo.click();await wait();assert.equal(server.kept.a.length,0,cell+': undone');
  card.remove();await wait();card=await again(t,f,cfg);assert.equal(told(card).undo||null,null,cell+': not offered twice');
  }finally{t.close();}
 }
});

test('a replaced card says nothing old, to nobody else and on no other card',async()=>{
 for(const [view,cfg] of Object.entries(VIEWS)){
  const t=page();try{const {f,server}=await start(t,[cfg]);server.normal=true;press(f.card,view);await wait();assert.ok(told(f.card).undo);
  f.card.remove();await wait();
  const other=await again(t,f,view==='tile'?VIEWS.compact:VIEWS.tile);assert.equal(told(other).text,'',view+': another card');other.remove();
  const mine=f.hass;f.hass={...mine,user:{id:'other',is_admin:false,is_active:true}};const theirs=await again(t,f,cfg);assert.equal(told(theirs).undo||null,null,view+': another user');theirs.remove();f.hass=mine;
  await f.advance(31000);const late=await again(t,f,cfg);assert.equal(told(late).undo||null,null,view+': after 30 seconds');
  }finally{t.close();}
 }
});

test('a save settled while its card is being replaced is not reported on the other card of the page',async t=>{
 const {f,server,sent}=await start(t,[VIEWS.compact,VIEWS.tile]);f.card._quickDiaperV54('wet');await wait();sent[0].reply=sent[0].add();
 f.card.remove();await wait();sent[0].resolve();await wait();
 assert.equal(told(f.cards[1]).text,'');const card=await again(t,f,VIEWS.compact);assert.match(told(card).text,/Saved: diaper wet/);assert.ok(told(card).undo);
 assert.equal(server.kept.a.length,1);
});

test('a replaced card does not repeat a refusal after a later success, nor a message that made room for a choice',async t=>{
 const {f}=await start(t,[{}]);let fail=true;const ask=f.hass.callWS;
 f.hass.callWS=r=>/timer_/.test(r.type)?(fail?Promise.reject(error('no')):Promise.resolve({entry_id:'a',timer:{startTime:f.w.Date.now()}})):ask(r);
 await f.card._changeBackendTimer('sleep','start');assert.match(told(f.card).text,/not confirmed/);fail=false;assert.equal(await f.card._changeBackendTimer('sleep','start'),true);
 f.card.remove();await wait();assert.equal(told(await again(t,f,{})).text,'');
 const small=await start(t,[VIEWS.compact]);small.server.normal=true;small.f.card._quickDiaperV54('wet');await wait();assert.ok(told(small.f.card).undo);
 small.f.card.shadowRoot.querySelector('[data-baby-quick="feeding"]').click();small.f.card.remove();await wait();assert.equal(told(await again(t,small.f,VIEWS.compact)).text,'');
});

test('Undo of a replaced card removes its own entry, once',async()=>{
 for(const [view,cfg] of Object.entries(VIEWS)){
  const t=page();try{const {f,server}=await start(t,[cfg]);server.normal=true;server.kept.a.push({category:'diapers',entry:{id:'older',type:'wet',time:'09:00',timestamp:f.w.Date.now()-3600000}});
  const deletes=[];server.write=r=>{deletes.push(r.record_id);const i=server.kept.a.findIndex(x=>x.entry.id===r.record_id);return {deleted:i>=0&&!!server.kept.a.splice(i,1)};};
  press(f.card,view);await wait();const id=server.kept.a.at(-1).entry.id;f.card.remove();await wait();const card=await again(t,f,cfg),undo=told(card).undo;
  undo.click();undo.click();await wait();undo.click();await wait();assert.deepEqual(deletes,[id],view);assert.deepEqual(server.kept.a.map(x=>x.entry.id),['older'],view);
  }finally{t.close();}
 }
});

test('two cards of one child on a view offer one Undo, also after both were replaced',async()=>{
 for(const [view,cfg] of Object.entries(VIEWS))for(const second of [cfg,{...cfg,title:'Second'},view==='tile'?VIEWS.compact:VIEWS.tile]){
  const cell=view+' / '+JSON.stringify(second),t=page();try{const {f,server}=await start(t,[cfg,second]);server.normal=true;undoable(server);
  press(f.card,view);await wait();assert.equal(f.cards.filter(c=>told(c).undo).length,1,cell);
  f.cards.forEach(c=>c.remove());await wait();const cards=[await again(t,f,cfg),await again(t,f,second)];
  for(const c of cards){c._lastHtml='';c._lastSmallStructureV53=null;c.renderCard();}
  assert.equal(cards.filter(c=>told(c).undo).length,1,cell+': replaced');cards.map(c=>told(c).undo).find(Boolean).click();await wait();
  assert.equal(server.kept.a.length,0,cell);for(const c of cards){c._lastHtml='';c._lastSmallStructureV53=null;c.renderCard();}assert.equal(cards.filter(c=>told(c).undo).length,0,cell+': used');
  }finally{t.close();}
 }
});

test('a message stays with its child and does not come back from another view',async()=>{
 for(const [view,cfg] of Object.entries(VIEWS)){
  const t=page();try{const {f,server,sent}=await start(t,[cfg]);const go=path=>f.w.history.pushState(null,'',path);go('/lovelace/one');server.normal=true;press(f.card,view);await wait();
  f.card._selectBaby(1);await wait();assert.equal(told(f.card).undo||null,null,view+': the other child');
  f.card.remove();await wait();const kids=f.server.kids;server.kids=['b'];let card=await again(t,f,cfg);assert.equal(told(card).undo||null,null,view+': a new card of the other child');card.remove();server.kids=kids;await wait();
  card=await again(t,f,cfg);press(card,view);await wait();assert.ok(told(card).undo);
  go('/lovelace/two');card.remove();await wait();go('/lovelace/one');f.w.document.body.append(card);await wait();assert.equal(told(card).undo||null,null,view+': the same card came back');card.remove();
  card=await again(t,f,cfg);assert.equal(told(card).undo||null,null,view+': a new card came back');
  press(card,view);await wait();card._selectBaby(1);await wait();go('/lovelace/two');card.remove();await wait();go('/lovelace/one');card=await again(t,f,cfg);assert.equal(told(card).undo||null,null,view+': left at the other child');
  // An answer that arrived meanwhile is news and is shown once.
  server.normal=false;press(card,view);await wait();const last=sent.at(-1);last.reply=last.add();go('/lovelace/two');card.remove();await wait();last.resolve();await wait();
  go('/lovelace/one');card=await again(t,f,cfg);assert.ok(told(card).undo,view+': news');go('/lovelace/two');card.remove();await wait();go('/lovelace/one');card=await again(t,f,cfg);assert.equal(told(card).undo||null,null,view+': only once');
  }finally{t.close();}
 }
});

test('a timer or an Undo cut off by a lost connection is said, also on the replacing card, not to another child or user',async()=>{
 for(const [view,cfg] of Object.entries(VIEWS))for(const what of ['timer','undo'])for(const place of ['stays','replaced','switched child','another user']){
  if(what==='undo'&&view==='full')continue;
  const cell=[view,what,place].join(' / '),t=page();try{const {f,server}=await start(t,[cfg]);server.normal=true;let card=f.card,cut;const ask=f.hass.callWS;
  if(what==='undo'){press(card,view);await wait();}
  f.hass.callWS=r=>/timer_|delete_/.test(r.type)?new Promise((_,no)=>{cut=()=>no(3);}):ask(r);
  if(what==='undo')told(card).undo.click();else if(view==='full')card.toggleBreastfeedingTimer('left');else card._quickBreastV54('left');
  await wait();assert.ok(cut,cell);
  if(place==='switched child')card._selectBaby(1);if(place==='another user')card.hass={...f.hass,user:{id:'other',is_admin:false,is_active:true}};
  f.hass.connection.socket.readyState=2;cut();await wait();f.drop();f.reconnect();
  if(place==='replaced'){card.remove();await wait();card=await again(t,f,cfg);}await wait();
  if(place==='stays'||place==='replaced')assert.match(told(card).text,/not confirmed/,cell);else assert.doesNotMatch(told(card).text,/not confirmed/,cell);
  }finally{t.close();}
 }
});

// Undo of a linked pair (feeding and lactation) whose answers get lost: at: which delete, how: after or before it was done.
const lossy=(server,lose=[])=>{const o={deletes:[]};server.write=r=>{
 assert.match(r.type,/delete_entry$/);const cut=lose[o.deletes.length];o.deletes.push(r.record_id);if(cut==='before')throw 3;
 const i=server.kept.a.findIndex(x=>x.category===r.category&&x.entry.id===r.record_id);if(i>=0)server.kept.a.splice(i,1);if(cut==='after')throw 3;return {deleted:i>=0};};return o;};
const fillFeeding=card=>{card.selectedTab='feeding';card.renderCard();for(const [id,value] of Object.entries(FORMS.feeding.fill))at(card,id).value=value;};
const floating=card=>card.shadowRoot.querySelector('[data-baby-undo-v544]');
const LOSSES={'first half, done':['after'],'first half, not done':['before'],'second half, done':[null,'after'],'second half, not done':[null,'before'],'both halves':['after','after'],'three times':['before','before','before']};

test('Undo of a pair can be repeated until both halves are gone: notice and floating Undo',async()=>{
 for(const [name,lose] of Object.entries(LOSSES))for(const kind of ['notice','floating','floating, replaced card','floating, another view']){
  const cell=name+' / '+kind,t=page();try{let s,card;
   if(kind==='notice'){s=await corrected(t,'feeding');s.sent[0].resolve();await wait();}
   else{s=await start(t,[{}]);s.server.normal=true;fillFeeding(s.f.card);at(s.f.card,'addFeedingBtn').click();await wait();}
   const {f,server}=s,o=lossy(server,lose);card=f.card;assert.equal(server.kept.a.length,2,cell);
   const button=()=>(kind==='notice'?noteOf(card,'feeding'):floating(card))?.querySelector('button');
   for(let i=0;i<lose.length;i++){
    if(lose[i]===null)continue;
    button().click();await wait();assert.ok(button(),cell+': still offered');assert.equal(button().disabled,false,cell);
    assert.match(card.shadowRoot.textContent,/Undo was not confirmed\. Try again\./,cell);
    await f.advance(120000);assert.ok(button(),cell+': without a time limit');
    if(kind==='floating, replaced card'){card.remove();await wait();card=await again(t,f,{});assert.ok(button(),cell+': new card');}
    if(kind==='floating, another view'){f.w.history.pushState(null,'','/lovelace/two');card.remove();await wait();f.w.history.pushState(null,'','/');card=await again(t,f,{});assert.ok(button(),cell+': back');}
   }
   button().click();await wait();assert.equal(server.kept.a.length,0,cell+': '+server.kept.a.map(x=>x.category));
   assert.equal(button()||null,null,cell+': done');assert.match(card.shadowRoot.textContent,/Entry undone\./,cell);assert.equal((card.feedingData.get('a')||[]).length+(card.lactationData.get('a')||[]).length,0,cell);
  }finally{t.close();}
 }
});

test('Undo on two identical cards at once removes the pair and shows no error on either',async()=>{
 for(const both of ['at once','one after another']){
  const t=page();try{const {f,server,sent}=await corrected(t,'feeding');sent[0].resolve();await wait();const o=lossy(server),second=await again(t,f,{}),cards=[f.card,second];
  server.kept.a.push({category:'feeding',entry:{id:'other',type:'bottle',time:'06:00',timestamp:f.w.Date.now()-9000000}});
  const buttons=cards.map(c=>noteOf(c,'feeding').querySelector('button'));buttons[0].click();if(both==='at once')buttons[1].click();await wait();
  assert.deepEqual(server.kept.a.map(x=>x.entry.id),['other'],both);for(const c of cards){assert.doesNotMatch(c.shadowRoot.textContent,/not confirmed/,both);assert.equal(noteOf(c,'feeding'),null,both);}
  }finally{t.close();}
 }
});

test('a quick Undo whose answer was lost can be repeated',async()=>{
 for(const variant of ['compact','tile'])for(const lose of ['after','before']){
  const t=page();try{const {f,server}=await start(t,[{variant}]);server.normal=true;press(f.card,variant);await wait();lossy(server,[lose]);
  told(f.card).undo.click();await wait();assert.match(told(f.card).text,/Undo was not confirmed/);assert.ok(told(f.card).undo,variant+lose);
  told(f.card).undo.click();await wait();assert.equal(told(f.card).text,'Entry undone.');assert.equal(server.kept.a.length,0);
  }finally{t.close();}
 }
});

test('Undo does not remove an entry that the card knows was changed since',async()=>{
 for(const kind of ['notice','floating','compact']){
  const t=page();try{let s;
  if(kind==='notice'){s=await corrected(t,'feeding');s.sent[0].resolve();await wait();}
  else{s=await start(t,[VIEWS[kind]||{}]);s.server.normal=true;if(kind==='floating'){fillFeeding(s.f.card);at(s.f.card,'addFeedingBtn').click();}else press(s.f.card,kind);await wait();}
  const {f,server}=s,o=lossy(server),count=server.kept.a.length,last=server.kept.a.at(-1);last.entry.notes='changed elsewhere';
  for(const tell of [...server.live])tell({data:{entry_id:'a',category:last.category}});await wait();
  (kind==='notice'?noteOf(f.card,'feeding').querySelector('button'):kind==='floating'?floating(f.card).querySelector('button'):told(f.card).undo).click();await wait();
  assert.equal(server.kept.a.length,count,kind);assert.deepEqual(o.deletes,[],kind);assert.match(f.card.shadowRoot.textContent,/The entry was changed in the meantime, so it was not undone\./,kind);
  }finally{t.close();}
 }
});

test('a message is shown for 30 seconds in all, however often the card is replaced',async()=>{
 for(const [view,cfg] of Object.entries(VIEWS)){
  const t=page();try{const {f,server}=await start(t,[cfg]);server.normal=true;press(f.card,view);await wait();let card=f.card;
  for(let i=0;i<2;i++){await f.advance(12000);card.remove();await wait();card=await again(t,f,cfg);assert.ok(told(card).undo,view);}
  await f.advance(5000);assert.ok(told(card).undo,view+': 29 s');await f.advance(1500);assert.equal(told(card).undo||null,null,view+': over 30 s');
  }finally{t.close();}
 }
});

test('the bar of an Undo that is always refused can be closed and does not come back',async t=>{
 const {f,server}=await start(t,[{}]);server.normal=true;let card=f.card;fillFeeding(card);at(card,'addFeedingBtn').click();await wait();
 floating(card).querySelectorAll('button')[1].click();assert.equal(floating(card),null,'an ordinary Undo can be closed too');card._lastHtml='';card.renderCard();assert.equal(floating(card),null);
 assert.equal(server.kept.a.length,2,'Close removes nothing');fillFeeding(card);at(card,'addFeedingBtn').click();await wait();
 server.write=()=>{throw error('unauthorized');};
 const view=card.ownerDocument.defaultView,clear=view.clearTimeout,own=[];
 for(let i=0;i<2;i++){
  const button=floating(card).querySelector('button'),cleared=[];view.clearTimeout=id=>{cleared.push(id);clear.call(view,id);};
  button.click();view.clearTimeout=clear;own.push(cleared[0]);await wait();
 }
 assert.ok(own[0]!==true&&own[0],'the first tap clears the timer of its bar');assert.equal(own[1],0,'the failed bar has none; true would clear timer 1 of the page');
 const [undo,close]=floating(card).querySelectorAll('button');assert.equal(undo.textContent,'Undo');assert.equal(close.textContent,'Close');
 for(const button of [undo,close])assert.deepEqual([button.style.whiteSpace,button.style.flexShrink],['nowrap','0'],button.textContent+' stays on one line');
 close.click();assert.equal(floating(card),null);card._lastHtml='';card.renderCard();assert.equal(floating(card),null,'a redraw');
 card.remove();await wait();card=await again(t,f,{});assert.equal(floating(card),null,'a new card');assert.equal(server.kept.a.length,4);
 fillFeeding(card);at(card,'addFeedingBtn').click();await wait();assert.match(floating(card).textContent,/Entry saved/);
});

test('one half removed, the other changed by somebody: the message says both',async()=>{
 for(const kind of ['notice','floating'])for(const [lose,left] of [[['after'],'lactation'],[[null,'before'],'lactation']]){
  const cell=kind+' / '+JSON.stringify(lose),t=page();try{let s;
  if(kind==='notice'){s=await corrected(t,'feeding');s.sent[0].resolve();await wait();}else{s=await start(t,[{}]);s.server.normal=true;fillFeeding(s.f.card);at(s.f.card,'addFeedingBtn').click();await wait();}
  const {f,server}=s;lossy(server,lose);const button=()=>(kind==='notice'?noteOf(f.card,'feeding'):floating(f.card)).querySelector('button');
  button().click();await wait();assert.deepEqual(server.kept.a.map(x=>x.category),[left],cell);server.kept.a[0].entry.notes='changed elsewhere';
  for(const category of ['feeding','lactation'])for(const tell of [...server.live])tell({data:{entry_id:'a',category}});await wait();
  button().click();await wait();assert.equal(server.kept.a.length,1,cell);
  assert.match(f.card.shadowRoot.textContent,/Part of the entry is already removed\. The rest stays because it was changed\./,cell);assert.doesNotMatch(f.card.shadowRoot.textContent,/so it was not undone/,cell);
  }finally{t.close();}
 }
});

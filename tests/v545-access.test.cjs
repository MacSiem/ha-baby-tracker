"use strict";
// 5.4.5: children and access that change while a card is open. No state may
// outlast its cause until the page is loaded again.
const {test}=require('node:test');const assert=require('node:assert/strict');const {open,wait,unknown,refuse}=require('./helpers/live-card.cjs');
const MIN=60000;

// What happened to the child in Home Assistant. `gone`: the records must not stay.
const STATES={
 present:{set(){},gone:false},
 'integration missing':{set(s){s.registered=false;},gone:false,silent:true},
 'Home Assistant starting':{set(s){s.state='STARTING';s.loaded=false;},gone:false,silent:true},
 denied:{set(s){s.kids=[];s.denied=['a'];},gone:true},
 'removed or disabled':{set(s){s.kids=[];},gone:true},
 restored:{set(s){s.kids=[];},gone:true,before:true},
};
// How the open card meets it.
const EVENTS={
 visible:async(f,change)=>{await change();},
 'hidden and shown':async(f,change)=>{await f.show(false);await change();await f.advance(10*MIN);await f.show(true);},
 reconnect:async(f,change)=>{f.drop();await wait();await change();f.reconnect();await wait();},
 'left and opened again':async(f,change)=>{f.card.remove();await wait();await change();f.w.document.body.append(f.card);await wait();},
 'form open':async(f,change)=>{await change();},
};
for(const [state,{set,gone,silent,before}] of Object.entries(STATES))for(const [event,meet] of Object.entries(EVENTS))test(`${state} × ${event}`,async t=>{
 const f=await open(t);await f.add();assert.equal(f.records(),1);
 const apply=async()=>{set(f.server);if(!silent)await f.notice();};
 const restore=async()=>{Object.assign(f.server,{registered:true,state:'RUNNING',loaded:true,kids:['a'],denied:[]});await f.notice();};
 if(event==='form open'){f.field().value='typed';f.field().focus();}
 if(before){await apply();await f.advance(MIN);assert.deepEqual(f.kids(),[]);await meet(f,restore);}
 else await meet(f,apply);
 if(gone&&!before){
  assert.equal(f.records(),0,'hidden at once');assert.doesNotMatch(f.card.shadowRoot.textContent,/Entries: 1|💧 Wet/);
  await f.advance(20000);assert.deepEqual(f.kids(),[]);assert.match(f.card.shadowRoot.textContent,/No children available|No available children|no.*child/i);
  f.take();await f.advance(10*MIN);const asked=f.take();assert.ok(asked.list_children<=20&&!asked.get_data,JSON.stringify(asked));
  await restore();if(!f.server.live.size)await f.advance(30000);
 }else if(!before){
  await f.advance(10*MIN);assert.deepEqual(f.kids(),['a'],'the child stays');
  if(event==='form open')assert.equal(f.field().value,'typed');
  await restore();await f.advance(30000);
 }
 // Back to normal without a reload of the page, a tap or further requests.
 assert.deepEqual(f.kids(),['a']);assert.equal(f.records(),1);assert.match(f.status(),/Entries: 1\./);assert.equal(f.server.live.size,1);
 if(event==='form open')assert.equal(f.field().value,'typed');
 await f.add();assert.equal(f.records(),2);f.take();await f.advance(10*MIN);assert.deepEqual(f.take(),{});
});

test('a visible card without a child asks once in 30 s and finds the child without any notice',async t=>{
 const f=await open(t,{kids:[]});assert.deepEqual(f.kids(),[]);f.take();
 await f.advance(29999);assert.deepEqual(f.take(),{});await f.advance(1);assert.deepEqual(f.take(),{list_children:1});
 await f.advance(5*MIN);assert.deepEqual(f.take(),{list_children:10});
 await f.show(false);await f.advance(5*MIN);assert.deepEqual(f.take(),{},'not while hidden');
 await f.show(true);assert.deepEqual(f.take(),{list_children:1});
 f.server.kids=['a'];await f.advance(30000);assert.deepEqual(f.take(),{list_children:1,get_data:6});assert.deepEqual(f.kids(),['a']);
 await f.advance(10*MIN);assert.deepEqual(f.take(),{});
});

test('a card set to one child waits for that child, also next to other children',async t=>{
 const f=await open(t,{kids:['a','b'],cfg:[{child:'a'}]});await f.add();f.server.kids=['b'];await f.notice();
 assert.match(f.card.shadowRoot.textContent,/selected child is unavailable/);assert.equal(f.records(),0);
 f.server.kids=['b','a'];await f.advance(30000);assert.equal(f.card.getCurrentBaby(),'a');assert.match(f.status(),/Entries: 1\./);
 // Another child chosen in the card settings while the first one is away.
 f.server.kids=['b'];await f.notice();f.card.setConfig({show_help:false,show_support:false,child:'b'});await wait();
 assert.equal(f.card.getCurrentBaby(),'b');assert.match(f.status(),/Entries: 1\./);
});

test('without the integration a card without a child asks nothing; the integration that starts is found',async t=>{
 const f=await open(t,{kids:[],components:['ha_baby_tracker']});f.take();
 f.card.hass={...f.hass,config:{time_zone:'UTC',components:[]}};await f.advance(5*MIN);assert.deepEqual(f.take(),{});
 f.server.kids=['a'];f.card.hass={...f.hass,config:{time_zone:'UTC',components:['ha_baby_tracker']}};await wait();assert.deepEqual(f.kids(),['a']);
});

test('a card that was opened without the integration switches to it when it starts',async t=>{
 const f=await open(t,{components:[],before:s=>{s.registered=false;}});
 assert.equal(f.card._backendAvailable,false);assert.equal(f.card._backendChecked,true);
 f.server.registered=true;await f.advance(5*MIN);assert.deepEqual(f.take().list_children,1,'only the first question');
 f.card.hass={...f.hass,config:{time_zone:'UTC',components:['ha_baby_tracker']}};await wait();
 assert.equal(f.card._backendAvailable,true);assert.deepEqual(f.kids(),['a']);
});

test('a refused read hides the records at once and a refusal does not wait for three checks',async t=>{
 for(const [code,left] of [['unauthorized',[]],['invalid_payload',['a']]]){
  const f=await open(t);await f.add();f.server.kids=[];if(code==='unauthorized')f.server.denied=['a'];f.take();
  f.card._loadBackendData();await wait();assert.equal(f.records(),0);assert.deepEqual(f.kids(),left,code);assert.equal(f.take().list_children,1);
  await f.advance(20000);assert.deepEqual(f.kids(),[],code);
 }
});

test('a refused save, undo or timer checks the access at once',async t=>{
 const entry=[{category:'diapers',entry:{type:'wet',time:'09:00',timestamp:Date.parse('2026-12-23T09:00:00Z')}}];
 const actions={save:f=>f.card._saveEntries(entry),timer:f=>f.card._changeBackendTimer('sleep','start'),
  'quick diaper':f=>f.card._quickDiaperV54('wet'),
  'quick undo':f=>{f.card._quickUndoV54={entryId:'a',category:'diapers',id:'r0',context:f.card._timerAuthorityV3()};return f.card._undoQuickV54();},
  undo:f=>{f.card._offerUndoV544([{category:'diapers',entry:{id:'r0'}}],'a',f.card._timerAuthorityV3());f.card.shadowRoot.querySelector('[data-baby-undo-v544] button').click();}};
 for(const [name,run] of Object.entries(actions)){
  const f=await open(t,{cfg:[name.startsWith('quick')?{variant:'compact'}:{}]});await f.add();f.server.write=()=>refuse('unauthorized');
  // The child is still allowed: nothing is lost.
  await run(f);await wait();assert.equal(f.records(),1,name);
  f.server.kids=[];f.server.denied=['a'];f.take();await run(f);await wait();
  assert.equal(f.take().list_children,1,name);assert.equal(f.records(),0,name);assert.deepEqual(f.kids(),[],name);
 }
});

test('three checks in a row must miss any child, not only the selected one, and the form stays',async t=>{
 const f=await open(t,{kids:['a','b']});f.server.registered=false;f.drop();f.reconnect();await wait();
 f.server.registered=true;f.server.kids=['a'];f.field().value='typed';
 await f.advance(3000);assert.deepEqual(f.kids(),['a','b']);assert.equal(f.field().value,'typed');
 f.server.kids=['a','b'];await f.advance(MIN);assert.deepEqual(f.kids(),['a','b']);assert.equal(f.field().value,'typed');f.take();await f.advance(10*MIN);assert.deepEqual(f.take(),{});
 // Quick repeated questions count as one.
 f.server.kids=['a'];for(let i=0;i<5;i++)await f.card._checkAccessV545();assert.deepEqual(f.kids(),['a','b']);
 // A child that really is gone leaves after the third check, without the form of the other one.
 f.drop();f.reconnect();await wait();await f.advance(MIN);assert.deepEqual(f.kids(),['a']);assert.equal(f.field().value,'typed');assert.match(f.status(),/Entries: 0\./);
});

test('a real change of access is applied at once and keeps what was typed for the same child and user',async t=>{
 const f=await open(t,{kids:['a','b']});f.field().value='typed';const time=f.field('feedingTime').value;f.field('feedingTime').value='07:07';
 f.server.features.export={visible:true,read:false,execute:false};await f.notice();
 assert.equal(f.card.babies[0].capabilities.features.export.read,false);assert.equal(f.field().value,'typed');assert.equal(f.field('feedingTime').value,'07:07');
 // An untouched form gets the current time, not the one from before the change.
 f.field().value='';f.field('feedingTime').value=time;f.field('feedingTime')._initialV545=time;f.card._keepDraftV545();f.field('feedingTime').value='01:01';f.card._restoreDraftV545();assert.equal(f.field('feedingTime').value,'01:01');
 // Nothing typed for one child appears for another child or user.
 f.field().value='private';f.server.kids=['b'];await f.notice();assert.equal(f.card.getCurrentBaby(),'b');assert.equal(f.field().value,'');
 f.field().value='private too';
 f.card.hass={...f.hass,user:{id:'other',is_admin:false,is_active:true}};await wait();assert.equal(f.field().value,'');
});

test('a notice during a check, or during the first load, is not lost',async t=>{
 const f=await open(t);await f.add();const ask=f.hass.callWS;let release;const gate=new Promise(r=>{release=r;});let first=true;
 f.card._hass.callWS=async r=>{const reply=await ask(r);if(r.type.endsWith('list_children')&&first){first=false;await gate;}return reply;};
 const pending=f.card._checkAccessV545();await wait();f.server.kids=[];await f.notice();release();await pending;await wait();
 assert.deepEqual(f.kids(),[]);assert.equal(f.records(),0);
 f.server.kids=['a'];const again=f.notice();f.server.kids=[];await f.notice();await again;await wait();assert.deepEqual(f.kids(),[]);
});

test('when only the subscription is missing, the diary is read once after it works again',async t=>{
 const f=await open(t);await f.add();const subscribe=f.hass.connection.subscribeMessage;let tries=0;f.hass.connection.subscribeMessage=async()=>{tries++;return unknown();};
 f.drop();f.reconnect();await wait();f.take();tries=0;await f.advance(18000+10*MIN);
 assert.deepEqual(f.take(),{list_children:23});assert.equal(tries,23);assert.match(f.status(),/Entries: 1\./);
 f.hass.connection.subscribeMessage=subscribe;f.server.store.diapers.push({id:'offline',type:'wet',timestamp:Date.parse('2026-12-23T09:00:00Z')});
 await f.advance(30000);assert.deepEqual(f.take(),{subscribe:1,list_children:1,get_data:6});assert.match(f.status(),/Entries: 2\./);
});

test('a form that is being filled in survives leaving the view and coming back',async t=>{
 const f=await open(t);f.field().value='typed';f.card.remove();await wait();f.w.document.body.append(f.card);await wait();assert.equal(f.field().value,'typed');
 // Not when the child went away in the meantime; it is back with the child.
 f.card.remove();f.server.kids=[];await wait();f.w.document.body.append(f.card);await wait();await f.advance(20000);assert.deepEqual(f.kids(),[]);
 f.server.kids=['a'];await f.notice();assert.equal(f.field().value,'typed');
 // A form that was saved or cleared stays empty.
 f.card._clearFormV545('feeding');f.card.remove();await wait();f.w.document.body.append(f.card);await wait();assert.equal(f.field().value,'');
});

test('records are hidden before the check is answered, and when only the check finds the child missing',async t=>{
 let f=await open(t);await f.add();const ask=f.hass.callWS;
 f.server.denied=['a'];f.card._hass.callWS=r=>r.type.endsWith('list_children')?new Promise(()=>{}):ask(r);
 f.card._loadBackendData();await wait();assert.equal(f.records(),0,'the check hangs');
 f=await open(t);await f.add();f.server.kids=[];await f.show(false);await f.advance(5*MIN);await f.show(true);
 assert.equal(f.records(),0,'no read was refused');assert.deepEqual(f.kids(),['a']);await f.advance(20000);assert.deepEqual(f.kids(),[]);
});

test('a change of one child does not drop another one that is reloading',async t=>{
 const f=await open(t,{kids:['a','b']});f.server.kids=['a'];await f.card._checkAccessV545();
 f.server.features.export={visible:true,read:false,execute:false};await f.card._checkAccessV545();await wait();
 assert.equal(f.card.babies[0].capabilities.features.export.read,false);assert.deepEqual(f.kids(),['a','b']);
});

for(const variant of ['compact','tile'])test(`a ${variant} card is drawn again after its child was away, after a changed rule and after a restart`,async t=>{
 const f=await open(t,{cfg:[{variant}]}),drawn=()=>{assert.doesNotMatch(f.card.shadowRoot.textContent,/Checking access|unavailable|No available/);assert.ok(f.card.shadowRoot.querySelector('[data-baby-open]'));};
 await f.add();drawn();f.server.kids=[];await f.notice();assert.equal(f.card.shadowRoot.querySelector('[data-baby-open]'),null);
 f.server.kids=['a'];await f.notice();assert.equal(f.records(),1);drawn();
 f.server.features.export={visible:true,read:false,execute:false};await f.notice();drawn();
 f.server.registered=false;f.drop();f.reconnect();await wait();f.server.registered=true;await f.advance(MIN);drawn();
});

test('a card that Home Assistant builds again takes over what was typed, only for the same card, child and user',async t=>{
 const again=async(f,config={},hass=f.hass)=>{const card=f.w.document.createElement('ha-baby-tracker');f.w.document.body.append(card);card.setConfig({show_help:false,show_support:false,...config});card.hass=hass;await wait();t.after(()=>card.remove());return card;};
 const typed=async()=>{const f=await open(t);await f.tab('diapers');f.field('diapersNotes').value='typed';f.drop();f.card.remove();await wait();f.reconnect();return f;};
 const notes=card=>{card.selectedTab='diapers';card.renderCard();return card.shadowRoot.getElementById('diapersNotes').value;};
 let f=await typed(),card=await again(f);assert.equal(card.selectedTab,'diapers');assert.equal(notes(card),'typed');
 card.remove();card.shadowRoot.getElementById('diapersNotes').value='';assert.equal(notes(await again(f)),'typed','left once more');
 f=await typed();assert.equal(notes(await again(f,{title:'Other card'})),'');assert.equal(notes(await again(f,{},{...f.hass,user:{id:'other',is_admin:false,is_active:true}})),'');
 await f.advance(16*MIN);assert.equal(notes(await again(f)),'','too old');
});

test('while Home Assistant starts the card says so instead of naming missing permissions',async t=>{
 const f=await open(t,{before:s=>{s.registered=false;s.state='STARTING';}});
 assert.match(f.card.shadowRoot.textContent,/not connected yet/);assert.doesNotMatch(f.card.shadowRoot.textContent,/No permission to run/);
 f.server.registered=true;f.server.state='RUNNING';await f.advance(5000);assert.deepEqual(f.kids(),['a']);assert.doesNotMatch(f.card.shadowRoot.textContent,/not connected yet/);
});

const unreadable=[{entry_id:'b',reason:'damaged',message:{en:'The diary cannot be read<b>: Ola.',pl:'Nie można odczytać dziennika: Ola.'}}];
test('a diary file that cannot be read is named on the card instead of an empty diary',async t=>{
 const text=f=>[...f.card.shadowRoot.querySelectorAll('p')].map(p=>p.textContent).join(' ');
 let f=await open(t,{kids:['b'],cfg:[{child:'b'}]});assert.deepEqual(f.kids(),['b']);
 f.server.kids=[];f.server.unreadable=unreadable;await f.notice();
 assert.match(text(f),/The diary cannot be read<b>: Ola/);assert.doesNotMatch(text(f),/unavailable|No children/);assert.equal(f.card.shadowRoot.querySelector('#addDiapersBtn'),null);
 f.server.kids=['b'];f.server.unreadable=[];await f.notice();assert.deepEqual(f.kids(),['b']);assert.doesNotMatch(text(f),/cannot be read/);
 f=await open(t,{kids:[]});assert.match(text(f),/No children/);f.server.unreadable=unreadable;await f.advance(MIN);assert.match(text(f),/cannot be read/,'also without a notice');
 f=await open(t);f.server.unreadable=unreadable;await f.notice();assert.deepEqual(f.kids(),['a']);assert.match(text(f),/cannot be read/,'next to a child that works');
 f=await open(t,{cfg:[{child:'a'}]});f.server.unreadable=unreadable;await f.notice();assert.doesNotMatch(text(f),/cannot be read/,'not on the card of another child');
});
test('the diary window of a child stays and explains when its file cannot be read',async t=>{
 const f=await open(t,{kids:['b'],cfg:[{variant:'compact',child:'b'}]}),{HTMLDialogElement}=f.w;HTMLDialogElement.prototype.showModal??=function(){this.open=true;};HTMLDialogElement.prototype.close??=function(){this.open=false;};
 const dialog=()=>f.w.document.querySelector('dialog[data-baby-diary]');
 f.card.shadowRoot.querySelector('[data-baby-open]').click();await wait();assert.ok(dialog());
 f.server.kids=[];f.server.unreadable=unreadable;await f.notice();f.card.hass={...f.hass};await wait();
 assert.ok(dialog(),'the window stays');assert.match([...dialog().querySelector('ha-baby-tracker').shadowRoot.querySelectorAll('p')].map(p=>p.textContent).join(' '),/cannot be read/);
});
for(const variant of ['compact','tile'])test(`a ${variant} card without a chosen child names a diary that cannot be read next to one that works`,async t=>{
 const f=await open(t,{cfg:[{variant}]}),text=()=>f.card.shadowRoot.querySelector('ha-card').textContent;assert.doesNotMatch(text(),/cannot be read/);
 f.server.unreadable=unreadable;await f.notice();assert.match(text(),/The diary cannot be read<b>: Ola/);assert.ok(f.card.shadowRoot.querySelector('[data-baby-open]'));
 f.server.unreadable=[];await f.notice();assert.doesNotMatch(text(),/cannot be read/);
});

// "Save", then away from the view before Home Assistant answers.
const saving=async t=>{
 const f=await open(t),sent=[];let answer;
 f.server.write=r=>{sent.push(r);return new Promise((resolve,reject)=>{answer=async ok=>{
  if(!ok)reject(Object.assign(Error('disk'),{code:'invalid_payload'}));
  else {const saved=r.entries.map((item,i)=>({...item,entry:{...item.entry,id:'n'+sent.length+i}}));for(const {category,entry} of saved)f.server.store[category].push(entry);resolve({entries:saved});for(const send of [...f.server.live])send({data:{entry_id:'a',category:'diapers'}});}
  await wait();};});};
 await f.tab('diapers');f.field('feedingNotes').value='other form';f.field('diapersNotes').value='typed';
 f.field('addDiapersBtn').click();await wait();assert.equal(sent.length,1);
 const field=(card,id='diapersNotes')=>card.shadowRoot.getElementById(id);
 const leave=async()=>{f.card.remove();await wait();},back=async()=>{f.w.document.body.append(f.card);await wait();return f.card;};
 const rebuilt=async()=>{const card=f.w.document.createElement('ha-baby-tracker');f.w.document.body.append(card);card.setConfig({show_help:false,show_support:false});card.hass=f.hass;await wait();t.after(()=>card.remove());card.selectedTab='diapers';card.renderCard();return card;};
 const tap=async card=>{field(card,'addDiapersBtn').click();await wait();};
 return {f,sent,answer:ok=>answer(ok),field,leave,back,rebuilt,tap};
};
for(const how of ['back','rebuilt']){
 test(`a record saved while the view was left is not offered for a second save (${how})`,async t=>{
  for(const when of ['answered away','answered after the return']){
   const s=await saving(t);await s.leave();if(when==='answered away')await s.answer(true);
   const card=await s[how]();
   if(when!=='answered away'){await s.tap(card);assert.equal(s.sent.length,1,'one save at a time');await s.answer(true);}
   assert.equal(s.field(card).value,'',when);assert.equal(s.f.records(card),1,when);
   assert.equal(s.field(card,'feedingNotes').value,'other form','another form keeps its text');
   const later=await(card.remove(),wait(),s.rebuilt());assert.equal(s.field(later).value,'','not later either');
  }
 });
 test(`a save that failed while the view was left keeps the text (${how})`,async t=>{
  for(const early of [true,false]){
   const s=await saving(t);await s.leave();if(early)await s.answer(false);const card=await s[how]();if(!early)await s.answer(false);
   assert.equal(s.field(card).value,'typed');assert.equal(s.f.records(card),0);if(!early)assert.match(card.shadowRoot.textContent,/Save was not confirmed/);
   s.tap(card);await wait();assert.equal(s.sent.length,2,'and can be saved again');
  }
 });
}

test('the diary window that stayed shows the diary again after the file is repaired, and closes with another child',async t=>{
 const f=await open(t,{kids:['b'],cfg:[{variant:'compact',child:'b'}]}),{HTMLDialogElement}=f.w;HTMLDialogElement.prototype.showModal??=function(){this.open=true;};HTMLDialogElement.prototype.close??=function(){this.open=false;};
 const dialog=()=>f.w.document.querySelector('dialog[data-baby-diary]'),inner=()=>dialog().querySelector('ha-baby-tracker'),hass=async()=>{f.card.hass={...f.hass};await wait();};
 f.card.shadowRoot.querySelector('[data-baby-open]').click();await wait();assert.ok(dialog());
 f.server.kids=[];f.server.unreadable=unreadable;await f.notice();await hass();assert.ok(dialog(),'the window stays');
 f.server.kids=['b'];f.server.unreadable=[];await f.notice();await hass();await hass();
 assert.ok(dialog(),'the window stays after the repair');assert.equal(inner().getCurrentBaby(),'b');assert.ok(inner().shadowRoot.querySelector('#addDiapersBtn, #addFeedingBtn'),'the diary');assert.doesNotMatch(inner().shadowRoot.textContent,/cannot be read/);
 f.server.kids=['b','a'];f.card.setConfig({show_help:false,show_support:false,variant:'compact',child:'a'});await wait();assert.equal(dialog(),null,'another child');
});

for(const [how,after] of [['gone',{kids:[]}],['added again under a new entry',{kids:['a']}]]){
 test(`the diary window that stayed closes when its child is ${how}`,async t=>{
  const f=await open(t,{kids:['b'],cfg:[{variant:'compact',child:'b'}]}),{HTMLDialogElement}=f.w;HTMLDialogElement.prototype.showModal??=function(){this.open=true;};HTMLDialogElement.prototype.close??=function(){this.open=false;};
  const dialog=()=>f.w.document.querySelector('dialog[data-baby-diary]'),hass=async()=>{f.card.hass={...f.hass};await wait();};
  f.card.shadowRoot.querySelector('[data-baby-open]').click();await wait();assert.ok(dialog());
  f.server.kids=[];f.server.unreadable=unreadable;await f.notice();await hass();assert.ok(dialog(),'the window stays');
  f.server.kids=after.kids;f.server.unreadable=[];await f.notice();await hass();await hass();
  assert.equal(dialog(),null,how);
 });
}

test('a diary window that only stayed for a while closes at the next change of source',()=>{
 const {createBabyDiaryV53}=require('../shared/ha-baby-diary.js');
 let closed=0,kept=false,source=['b',1];
 const owner={showDialog(request){request.owner=this;this.request=request;},closeDialog(){closed++;this.request.closed=true;}};
 const win={customElements:{get:()=>true},location:{pathname:'/',search:'',hash:''},navigator:{onLine:true}};
 const doc={defaultView:win,createElement:()=>owner,body:{append(){}}};
 const hass={user:{id:'u',is_admin:true},connection:{connected:true}};
 const diary=createBabyDiaryV53({host:{ownerDocument:doc,isConnected:true},getHass:()=>hass,getConfig:()=>({}),getSourceKey:()=>source,keeps:()=>kept});
 diary.open('diapers');
 kept=true;diary.update();kept=false;diary.update();assert.equal(closed,0,'the same source again');
 source=['b',2];diary.update();assert.equal(closed,1);
});


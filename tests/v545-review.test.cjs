"use strict";
// Six rules of 5.4.5: a confirmed save is not saved again, a failure stays under its
// button, an entry has the hour that was typed, nothing moves under the finger on
// other tabs, no wish is lost without a trace, and the focus never lands on Stop by itself.
const {test}=require('node:test');const assert=require('node:assert/strict');
const {open,wait}=require('./helpers/live-card.cjs');

const at=(card,id)=>card.shadowRoot.getElementById(id);
const bar=card=>card.shadowRoot.querySelector('[data-baby-bar]');
const focus=card=>card.shadowRoot.activeElement;
const said=card=>[...card.shadowRoot.querySelectorAll('[role=alert],[role=status]')].map(x=>x.textContent).join('|');
const set=(card,id,value)=>{at(card,id).value=value;at(card,id).dispatchEvent(new (card.ownerDocument.defaultView.Event)('input',{bubbles:true,composed:true}));};

// `now` and `zone`: the clock of the browser and the zone of Home Assistant. `answer` decides how a write ends.
async function start(t,{now,zone='UTC',cfg=[{}],tab,kids}={}) {
 const f=await open(t,{cards:cfg.length,cfg,...(kids?{kids}:{})}),{w,card}=f,s={f,card,calls:[],sent:[],answer:null,timers:{sleep:null,bf:null},kept:f.server.store};
 if(now){let clock=Date.parse(now);w.Date.now=()=>clock;const advance=f.advance;f.advance=ms=>{clock+=ms;return advance(ms);};s.clock=value=>{clock=Date.parse(value);};}
 const ask=f.hass.callWS,callWS=async r=>{const name=r.type.split('/')[1];
  if(!/^(add_|delete_|timer_)/.test(name)){const reply=await ask(r);if(reply?.running_timers)reply.running_timers={...s.timers};return reply;}
  s.calls.push(name);s.sent.push(structuredClone(r));let reply;const answer=s.answer;if(answer==='refuse')throw Object.assign(Error('no'),{code:'unknown_error'});
  if(name==='add_entries')reply={entry_id:r.entry_id,entries:r.entries.map(({category,entry})=>{if(!s.kept[category].some(x=>x.id===entry.id))s.kept[category].push({...entry});return {category,entry:{...entry}};})};
  else if(name==='delete_entry'){const rows=s.kept[r.category],i=rows.findIndex(x=>x.id===r.record_id);if(i>=0)rows.splice(i,1);reply={deleted:i>=0};}
  else if(name==='timer_start')reply={entry_id:r.entry_id,timer:s.timers[r.kind]={startTime:w.Date.now(),...(r.side?{side:r.side}:{})}};
  else{const entry={id:'t'+s.calls.length,...s.timers[r.kind],duration:0};s.timers[r.kind]=null;reply={entry_id:r.entry_id,category:r.kind==='sleep'?'sleep':'bf_sessions',entry};}
  if(answer)await answer;if(s.answer==='lost')throw 3;return reply;};
 for(const c of f.cards)c.hass={...f.hass,callWS,config:{time_zone:zone}};await wait();
 s.hold=()=>{let release;s.answer=new Promise(r=>{release=r;});return how=>{s.answer=how||null;release();return wait();};};
 s.tap=async(node,x=0,y=0)=>{node.dispatchEvent(new w.MouseEvent('click',{bubbles:true,composed:true,cancelable:true,detail:1,clientX:x,clientY:y}));await wait();};
 s.changed=async category=>{for(const send of [...f.server.live])send({data:{entry_id:'a',category}});await wait();};
 s.show=async name=>{card.selectedTab=name;card._lastHtml='';card.renderCard();await wait();};
 if(tab)await s.show(tab);return s;
}

for(const [name,button,note] of [['diapers','addDiapersBtn','diapersNotes'],['lactation','addLactationBtn','lactationNotes']])test(`1. ${name}: a save confirmed by a read after a lost reply is not saved again`,async t=>{
 for(const gap of [50,500,900,1400]){
  const s=await start(t,{tab:name}),{f,card}=s,count=()=>s.kept[name].length;set(card,note,'x');
  s.answer='lost';await s.tap(at(card,button));s.answer=null;await s.changed(name);
  assert.equal(at(card,note).value,'');assert.match(said(card),/Entry saved\./);assert.doesNotMatch(said(card),/not confirmed/,'one message, not two');
  await f.advance(gap);await s.tap(at(card,button));assert.equal(count(),1,`again after ${gap} ms`);
  set(card,note,'new text');await s.tap(at(card,button));assert.equal(count(),2,'typing makes it a new entry at once');
 }
 const s=await start(t,{tab:name});s.answer='lost';await s.tap(at(s.card,button));s.answer=null;await s.changed(name);
 await s.f.advance(5000);s.f.drop();await wait();s.f.reconnect();await wait();await s.f.advance(300);const before=s.kept[name].length;
 await s.tap(at(s.card,button));assert.equal(s.kept[name].length,before,'300 ms after the connection is back');
 await s.f.advance(1500);await s.tap(at(s.card,button));assert.equal(s.kept[name].length,before+1,'on purpose, later');
});

test('2. a failed save stays in the page under its button until the next try or Close',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,add=()=>at(card,'addDiapersBtn'),error=()=>card.shadowRoot.querySelector('[role=alert]');
 s.answer='refuse';await s.tap(add());assert.match(error().textContent,/Save was not confirmed/);
 assert.equal(error().previousElementSibling,add().closest('.button-group'));assert.equal(error().style.position,'');
 await f.advance(60000);assert.ok(error()?.isConnected,'still there after a minute');
 card._lastHtml='';card.renderCard();assert.match(error().textContent,/Save was not confirmed/,'and after a redraw');
 error().querySelector('button').focus();await s.tap(error().querySelector('button'));assert.equal(error(),null);assert.equal(focus(card),add());
 card._lastHtml='';card.renderCard();assert.equal(error(),null,'closed for good');
 await f.advance(600);await s.tap(add());assert.ok(error());s.answer=null;await f.advance(100);await s.tap(add());
 assert.equal(error(),null);assert.match(bar(card).textContent,/Entry saved/);assert.equal(s.kept.diapers.length,1);
});

test('2. a tap where the button was before the page made room for the message is the next try',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,add=at(card,'addDiapersBtn');let top=600;
 add.getBoundingClientRect=()=>({left:0,top,width:100,height:44,right:100,bottom:top+44});
 s.answer='refuse';await s.tap(add,50,620);top=520;s.answer=null;await f.advance(300);await s.tap(bar(card).firstElementChild,50,620);
 assert.equal(s.kept.diapers.length,1);
});

test('3. an entry has the hour that was typed, in the zone of Home Assistant',async t=>{
 // [now, typed, instant, hint]
 for(const [now,typed,expected,hint] of [
  ['2026-12-23T21:07:00Z','07:15','2026-12-23T06:15:00Z',''],
  ['2026-12-22T23:20:00Z','23:40','2026-12-22T22:40:00Z','yesterday 23:40'],
  ['2026-12-23T09:00:00Z','10:05','2026-12-23T09:05:00Z',''],
  ['2026-12-23T09:00:00Z','10:06','2026-12-22T09:06:00Z','yesterday 10:06'],
  ['2026-10-25T02:30:00Z','02:30','2026-10-25T01:30:00Z',''],
  ['2026-10-25T00:40:00Z','02:30','2026-10-25T00:30:00Z',''],
  ['2026-03-29T03:00:00Z','02:30','2026-03-29T01:30:00Z',''],
  ['2026-12-23T22:59:00Z','00:02','2026-12-23T23:02:00Z','tomorrow 00:02'],
  ['2026-12-23T22:57:00Z','00:03','2026-12-22T23:03:00Z',''],
 ])for(const [name,field,button] of [['diapers','diapersTime','addDiapersBtn'],['feeding','feedingTime','addFeedingBtn'],['lactation','lactationTime','addLactationBtn']]){
  const s=await start(t,{now,zone:'Europe/Warsaw',tab:name}),{card}=s;set(card,field,typed);
  const text=card.shadowRoot.querySelector(`[data-baby-when="${field}"]`).textContent,cell=[now,typed,name].join(' ');
  assert.equal(/(yesterday|tomorrow) \d\d:\d\d/.exec(text)?.[0]||'',hint,cell+': said before saving');
  if(name==='feeding')set(card,'feedingAmount','10');if(name==='lactation')set(card,'lactationDuration','10');
  await s.tap(at(card,button));const row=s.kept[name][0];assert.ok(row,cell);
  assert.equal(new Date(row.timestamp??row.ts).toISOString().replace('.000',''),expected,cell);assert.equal(row.time,typed,cell);
  if(row.date)assert.equal(row.date,new Date(Date.parse(expected)).toLocaleDateString('en-CA',{timeZone:'Europe/Warsaw'}),cell);
 }
});

test('3. an untouched hour is the hour of saving, and a retry keeps the first one',async t=>{
 const s=await start(t,{now:'2026-12-23T10:00:00Z',zone:'America/New_York',tab:'diapers'}),{card}=s;
 assert.equal(at(card,'diapersTime').value,'05:00','the clock of Home Assistant, not of the phone');
 s.clock('2026-12-23T12:30:00Z');await s.tap(at(card,'addDiapersBtn'));assert.equal(s.kept.diapers[0].time,'07:30');assert.equal(s.kept.diapers[0].timestamp,Date.parse('2026-12-23T12:30:00Z'));
 await s.f.advance(1500);s.answer='refuse';set(card,'diapersNotes','n');await s.tap(at(card,'addDiapersBtn'));const sent=s.sent.at(-1).entries[0].entry;
 s.answer=null;await s.f.advance(120000);await s.tap(at(card,'addDiapersBtn'));assert.equal(s.kept.diapers.length,2);assert.deepEqual([s.kept.diapers[1].id,s.kept.diapers[1].timestamp],[sent.id,sent.timestamp]);
});

test('3. a sleep typed by hand has the full date in the zone of Home Assistant and ends when it ended',async t=>{
 const s=await start(t,{now:'2026-12-23T10:00:00Z',zone:'America/New_York',tab:'sleep'}),{card}=s;
 assert.match(card.shadowRoot.querySelector('label[for=sleepFromTime]').textContent,/Sleep From( · time zone America\/New_York)?$/);
 card._formatV53=(f=>()=>({...f.call(card),timeZone:'Europe/Warsaw'}))(card._formatV53);set(card,'sleepFromTime','2026-12-22T22:00');assert.match(card.shadowRoot.querySelector('label[for=sleepFromTime]').textContent,/ · time zone America\/New_York$/);set(card,'sleepToTime','2026-12-23T01:00');await s.tap(at(card,'addSleepBtn'));const [row]=s.kept.sleep;
 assert.equal(row.startTime,Date.parse('2026-12-23T03:00:00Z'));assert.equal(row.endTime,Date.parse('2026-12-23T06:00:00Z'));assert.equal(row.timestamp,row.endTime);assert.equal(row.date,'2026-12-22');
});

test('4. on another tab the message lies over the title and moves nothing',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s;
 for(const [answer,text] of [[null,/Entry saved/],['fails',/not confirmed/]]){
  let release,fail;s.answer=new Promise((yes,no)=>{release=yes;fail=no;});await s.tap(at(card,'addDiapersBtn'));await f.tab('history');
  s.answer=null;if(answer){s.kept.diapers.pop();fail(Object.assign(Error('no'),{code:'unknown_error'}));}else release();await wait();
  const shown=()=>answer?card.shadowRoot.querySelector('[role=alert]'):bar(card);
  assert.equal(shown().parentElement,card.shadowRoot.querySelector('.card-header'));assert.ok(shown().hasAttribute('data-away'));assert.match(shown().textContent,text);
  assert.match([...card.shadowRoot.querySelectorAll('style')].map(x=>x.textContent).join(''),/\[data-baby-bar\]\[data-away\] \{ position:absolute/);
  assert.equal(at(card,'history-tab').querySelector('[data-baby-bar]'),null);
  await f.tab('diapers');assert.ok(!shown().hasAttribute('data-away'));assert.equal(shown().previousElementSibling,at(card,'addDiapersBtn').closest('.button-group'));
  await f.advance(1100);
 }
});

test('5. End Sleep works 300 to 900 ms after Start, a double tap still starts once',async t=>{
 for(const gap of [100,200,300,600,900]){
  const s=await start(t,{tab:'sleep'}),{f,card}=s,place=(id,on)=>{at(card,id).getBoundingClientRect=()=>on?{left:0,top:100,width:100,height:44}:{left:0,top:0,width:0,height:0};};
  place('startSleepBtn',true);await s.tap(at(card,'startSleepBtn'),50,120);place('startSleepBtn',false);place('stopSleepBtn',true);
  await f.advance(gap);await s.tap(at(card,'stopSleepBtn'),50,120);assert.deepEqual(s.calls,gap<300?['timer_start']:['timer_start','timer_stop'],gap+' ms');
 }
});

test('5. a second entry 1.2 s later is saved with a slow answer too; a run of taps is one entry',async t=>{
 for(const reply of [0,300]){
  const s=await start(t,{tab:'diapers'}),{f,card}=s,add=()=>at(card,'addDiapersBtn');
  for(let i=0;i<2;i++){const release=s.hold();await s.tap(add());await f.advance(reply);await release();await f.advance(1200-reply);}
  assert.equal(s.kept.diapers.length,2,`answer after ${reply} ms`);
 }
 const s=await start(t,{tab:'diapers'});for(let i=0;i<8;i++){await s.tap(at(s.card,'addDiapersBtn'));await s.f.advance(300);}
 assert.equal(s.kept.diapers.length,1,'8 taps, 300 ms apart');
});

test('5. a press during a slow save says that the save is still under way',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,release=s.hold();await s.tap(at(card,'addDiapersBtn'));await f.advance(1000);await s.tap(at(card,'addDiapersBtn'));
 assert.match(said(card),/still being saved/);await release();assert.equal(s.kept.diapers.length,1);
});

test('6. a sleep started elsewhere does not put the focus on End Sleep; the own press does',async t=>{
 const s=await start(t,{tab:'sleep'}),{f,card}=s;at(card,'startSleepBtn').focus();s.timers.sleep={startTime:f.w.Date.now()};await s.changed('running_timers');
 assert.equal(at(card,'stopSleepBtn').style.display,'block');assert.equal(focus(card)?.dataset.tab,'sleep');
 const own=await start(t,{tab:'sleep'});at(own.card,'startSleepBtn').focus();await own.tap(at(own.card,'startSleepBtn'));assert.equal(focus(own.card)?.id,'stopSleepBtn');
});

// A save whose reply was lost and that a read then shows as saved; long after, the connection drops and comes back.
async function heldThenReconnect(s,press,age) {
 s.answer='lost';await press();s.answer=null;await s.changed('diapers');assert.equal(s.kept.diapers.length,1);
 await s.f.advance(age);s.f.drop();await wait();s.f.reconnect();await wait();await s.f.advance(300);await press();
}

test('7. a hold that ran out long ago is not revived by a reconnect',async t=>{
 const full=await start(t,{tab:'diapers'});await heldThenReconnect(full,()=>full.tap(at(full.card,'addDiapersBtn')),600000);
 assert.equal(full.kept.diapers.length,2,'full card');
 // Compact: the Tile has no quick button that saves an entry, only the feeding timers.
 const s=await start(t,{cfg:[{variant:'compact'}]}),q=sel=>s.card.shadowRoot.querySelector(sel);
 await heldThenReconnect(s,async()=>{await s.tap(q('[data-baby-quick="diapers"]'));await s.f.advance(600);await s.tap(q('[data-baby-quick-choice="wet"]'));},600000);
 assert.equal(s.kept.diapers.length,2,'compact');
});

test('7. the hold of one child does not stop Add for another',async t=>{
 const s=await start(t,{cfg:[{},{}],kids:['a','b']}),[one,two]=s.f.cards;
 two.selectedBaby=1;for(const card of s.f.cards){card.selectedTab='diapers';card._lastHtml='';card.renderCard();}await wait();
 assert.notEqual(one.getCurrentBaby(),two.getCurrentBaby());
 s.answer='lost';await s.tap(at(one,'addDiapersBtn'));s.answer=null;await s.changed('diapers');await s.f.advance(600);
 await s.tap(at(one,'addDiapersBtn'));assert.equal(s.kept.diapers.length,1,'the same child: held');
 await s.tap(at(two,'addDiapersBtn'));assert.equal(s.kept.diapers.length,2,'the other child');
});

test('8. a message stands beside the Undo of the entry saved before, also after a redraw',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,q=sel=>card.shadowRoot.querySelector(sel);
 const undo=()=>q('[data-baby-undo-v544]'),redraw=()=>{card._lastHtml='';card.renderCard();};
 await s.tap(at(card,'addDiapersBtn'));assert.ok(undo());
 await f.advance(1100);s.answer='refuse';await s.tap(at(card,'addDiapersBtn'));
 assert.match(q('[role=alert]').textContent,/not confirmed/);assert.ok(undo(),'after a failure');
 assert.equal(q('[role=alert]').previousElementSibling,at(card,'addDiapersBtn').closest('.button-group'));
 redraw();assert.ok(q('[role=alert]'));assert.ok(undo(),'after a redraw');
 await s.tap(q('[role=alert] button'));assert.equal(q('[role=alert]'),null);assert.ok(undo(),'after Close');redraw();assert.ok(undo());assert.equal(q('[role=alert]'),null);
 s.answer=null;card._backendConnectionNotice();assert.ok(q('[role=alert]'));assert.ok(undo(),'after the notice about the connection');
 await f.tab('lactation');const release=s.hold();await s.tap(at(card,'addLactationBtn'));await f.advance(1100);await s.tap(at(card,'addLactationBtn'));
 assert.match(said(card),/still being saved/);assert.ok(undo(),'while another save is under way');await release();
});

test('8. Undo beside a failure removes the entry and the failure stays',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,q=sel=>card.shadowRoot.querySelector(sel);
 await s.tap(at(card,'addDiapersBtn'));await f.advance(1100);s.answer='refuse';await s.tap(at(card,'addDiapersBtn'));s.answer=null;
 await f.advance(1100);await s.tap(q('[data-baby-undo-v544] button'));assert.equal(s.kept.diapers.length,0);
 card._lastHtml='';card.renderCard();assert.equal(q('[data-baby-undo-v544] button'),null,'the removed entry is not offered again');
});

test('9. a time field that is being edited is not overwritten by the minute tick',async t=>{
 const s=await start(t,{now:'2026-12-23T10:00:00Z',tab:'diapers'}),{f,card}=s;let tick;
 f.w.clearInterval(card._minuteTickV54);card._minuteTickV54=null;const real=f.w.setInterval;f.w.setInterval=fn=>{tick=fn;return 0;};card._startMinuteTickV54();f.w.setInterval=real;
 at(card,'diapersTime').focus();s.clock('2026-12-23T10:05:00Z');tick();assert.equal(at(card,'diapersTime').value,'10:00');
 at(card,'diapersTime').blur();tick();assert.equal(at(card,'diapersTime').value,'10:05');
});

for(const [name,field,button,fill] of [['diapers','diapersTime','addDiapersBtn'],['feeding','feedingTime','addFeedingBtn','feedingAmount'],['lactation','lactationTime','addLactationBtn','lactationDuration']])test(`9. ${name}: a time that was emptied or left unfinished is not saved as now`,async t=>{
 const s=await start(t,{tab:name}),{f,card}=s,alerts=[];f.w.alert=message=>alerts.push(message);
 if(fill)set(card,fill,'10');set(card,field,'07:15');set(card,field,'');await s.tap(at(card,button));
 assert.equal(s.kept[name].length,0);assert.equal(alerts.length,1);
 set(card,field,'07:15');await s.tap(at(card,button));assert.equal(s.kept[name].length,1);assert.equal(s.kept[name][0].time,'07:15');
});

test('10. on another tab the failure and the Undo stand one below the other',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,q=sel=>card.shadowRoot.querySelector(sel),top=sel=>q(sel+'[data-away]')?.style.top;
 const both=async()=>{await s.tap(at(card,'addDiapersBtn'));await f.advance(1100);s.answer='refuse';await s.tap(at(card,'addDiapersBtn'));s.answer=null;await f.tab('history');assert.deepEqual([top('[role=alert]'),top('[data-baby-undo-v544]')],['-12px','32px']);};
 await both();await s.tap(q('[role=alert] button'));assert.equal(top('[data-baby-undo-v544]'),'32px','nothing moves after Close');
 await f.tab('diapers');await f.tab('history');assert.equal(top('[data-baby-undo-v544]'),'-12px','placed anew with the tab');
 await s.tap(q('[data-baby-undo-v544] button'));assert.equal(s.kept.diapers.length,0);
 await f.tab('diapers');await f.advance(1100);await both();await f.advance(30000);assert.equal(q('[data-baby-undo-v544]'),null,'Undo ran out');
 assert.equal(top('[role=alert]'),'-12px','the failure stays where it was');card._lastHtml='';card.renderCard();assert.equal(top('[role=alert]'),'-12px','also after a redraw');
});

test('11. a failed Undo keeps the failure of the save, also after a redraw; a successful one too',async t=>{
 const s=await start(t,{tab:'diapers'}),{f,card}=s,q=sel=>card.shadowRoot.querySelector(sel),redraw=()=>{card._lastHtml='';card.renderCard();};
 await s.tap(at(card,'addDiapersBtn'));await f.advance(1100);s.answer='refuse';await s.tap(at(card,'addDiapersBtn'));
 await f.advance(1100);await s.tap(q('[data-baby-undo-v544] button'));
 const both=label=>{assert.match(q('[role=alert]')?.textContent||'',/Save was not confirmed/,label);assert.match(q('[data-baby-undo-v544]')?.textContent||'',/Undo was not confirmed/,label);};
 both('at once');redraw();both('after a redraw');redraw();both('after a second one');
 s.answer=null;await f.advance(1100);await s.tap(q('[data-baby-undo-v544] button'));assert.equal(s.kept.diapers.length,0);
 assert.match(q('[role=alert]')?.textContent||'',/Save was not confirmed/,'the entry was removed, the other one is still not saved');
 redraw();assert.match(q('[role=alert]')?.textContent||'',/Save was not confirmed/);assert.equal(q('[data-baby-undo-v544]'),null);
});

test('12. an emptied time is still asked for after a redraw and in a new card',async t=>{
 for(const [name,field,button,fill] of [['lactation','lactationTime','addLactationBtn','lactationDuration'],['diapers','diapersTime','addDiapersBtn']]){
  const s=await start(t,{tab:name}),{f,card}=s,alerts=[];f.w.alert=message=>alerts.push(message);
  if(fill)set(card,fill,'10');set(card,field,'07:15');set(card,field,'');
  card._lastHtml='';card.renderCard();await s.tap(at(card,button));assert.equal(s.kept[name].length,0,name+' redraw');
  const next=f.w.document.createElement('ha-baby-tracker'),hass=card._hass;card.remove();f.w.document.body.append(next);next.setConfig({show_help:false,show_support:false});next.hass=hass;await wait();await f.advance(1100);
  assert.equal(at(next,field).value,'',name);await s.tap(at(next,button));assert.equal(s.kept[name].length,0,name+' new card');assert.equal(alerts.length,2,name);
 }
});

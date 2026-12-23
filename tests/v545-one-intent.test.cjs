"use strict";
// One intent is one record, whatever the finger or the key does; the focus never
// falls off the card; the message with Undo covers nothing; the look of buttons
// that are off. jsdom has no layout, so the places come from the test.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');
const {open,wait}=require('./helpers/live-card.cjs');const installDialog=require('./helpers/native-dialog.cjs');

const FORMS={
 feeding:{button:'addFeedingBtn',fill:{feedingType:'bottle',feedingTime:'07:15',feedingAmount:'120'}},
 lactation:{button:'addLactationBtn',fill:{lactationType:'pump',lactationTime:'07:15',lactationAmount:'80'}},
 diapers:{button:'addDiapersBtn',fill:{diapersType:'wet',diapersTime:'07:15'}},
 sleep:{button:'addSleepBtn',fill:{sleepFromTime:'2026-12-23T01:00',sleepToTime:'2026-12-23T03:00'}},
 growth:{button:'addGrowthBtn',fill:{growthType:'height',growthValue:'54.5',growthDate:'2026-12-20'}},
};
const at=(card,id)=>card.shadowRoot.getElementById(id);
const bar=card=>card.shadowRoot.querySelector('[data-baby-undo-v544]');
// jsdom does not apply the styles of a shadow root; these are its rules that match a node.
const rules=(node,property)=>[...node.getRootNode().querySelectorAll('style')].flatMap(x=>{const copy=node.ownerDocument.createElement('style');copy.textContent=x.textContent;node.ownerDocument.head.append(copy);const list=[...copy.sheet.cssRules];copy.remove();return list;}).filter(x=>x.selectorText&&!x.selectorText.includes(':host')&&node.matches(x.selectorText)).map(x=>x.style.getPropertyValue(property)).filter(Boolean);
const focus=card=>card.shadowRoot.activeElement;
// Home Assistant with a diary and timers; `slow` holds every write until it is released.
async function start(t,cfg=[{}],options={}) {
 const f=await open(t,{cards:cfg.length,cfg,...options}),s={f,card:f.card,calls:[],slow:null,refuse:null,timers:{sleep:null,bf:null}};
 s.kept=f.server.store;const ask=f.hass.callWS;
 f.hass.callWS=async r=>{const name=r.type.split('/')[1];if(!/^(add_|delete_|timer_)/.test(name)){const reply=await ask(r);if(reply?.running_timers)reply.running_timers={...s.timers};return reply;}
  s.calls.push(name);if(s.slow)await s.slow;if(s.refuse?.test(name))throw Object.assign(Error('no'),{code:'invalid_payload'});
  if(name==='add_entries')return {entry_id:r.entry_id,entries:r.entries.map(({category,entry})=>{if(!s.kept[category].some(x=>x.id===entry.id))s.kept[category].push({...entry});return {category,entry:{...entry}};})};
  if(name==='delete_entry'){const rows=s.kept[r.category],i=rows.findIndex(x=>x.id===r.record_id);if(i>=0)rows.splice(i,1);return {deleted:i>=0};}
  if(name==='timer_start'){s.timers[r.kind]={startTime:f.w.Date.now(),...(r.side?{side:r.side}:{})};return {entry_id:r.entry_id,timer:s.timers[r.kind]};}
  const timer=s.timers[r.kind];s.timers[r.kind]=null;const category=r.kind==='sleep'?'sleep':'bf_sessions',entry={id:'t'+s.calls.length,...timer,duration:0};s.kept[category].push(entry);return {entry_id:r.entry_id,category,entry};};
 s.hold=()=>{let release;s.slow=new Promise(r=>{release=r;});return()=>{s.slow=null;release();};};
 // A finger at x,y: whatever lies there gets the click. Enter: the focused element, again and again while it is held.
 s.place=(node,left,top,width=100,height=44)=>{node.getBoundingClientRect=()=>node.isConnected?{left,top,width,height,right:left+width,bottom:top+height}:{left:0,top:0,width:0,height:0,right:0,bottom:0};};
 s.tap=(node,x=0,y=0,detail=1)=>node.dispatchEvent(new f.w.MouseEvent('click',{bubbles:true,composed:true,cancelable:true,detail,clientX:x,clientY:y}));
 s.enter=(card=s.card,repeat=false)=>{const node=focus(card);if(node&&node.dispatchEvent(new f.w.KeyboardEvent('keydown',{key:'Enter',repeat,bubbles:true,composed:true,cancelable:true})))node.click();};
 s.holdEnter=async(card=s.card)=>{s.enter(card);await wait();await f.advance(500);for(let i=0;i<15;i++){s.enter(card,true);await f.advance(33);}};
 s.fill=name=>{for(const [id,value] of Object.entries(FORMS[name].fill))at(s.card,id).value=value;};
 s.show=async name=>{s.card.selectedTab=name;s.card.renderCard();await wait();};
 return s;
}

for(const [name,{button}] of Object.entries(FORMS))test(`${name}: a held Enter and two presses save one entry, a later press saves the next one`,async t=>{
 const s=await start(t),{f,card}=s;await s.show(name);const count=()=>s.kept[name].length,add=()=>at(card,button);
 s.fill(name);add().focus();await s.holdEnter();assert.equal(count(),1,'held Enter');
 for(const gap of [70,250,400,600]){
  await f.advance(1100);const before=count();s.fill(name);s.tap(add());await wait();await f.advance(gap);s.fill(name);s.tap(add());await wait();
  assert.equal(count(),before+1,`two taps ${gap} ms apart`);
  await f.advance(1100);s.tap(add());await wait();assert.equal(count(),before+2,'on purpose, after a moment');
 }
});

test('the second press is dropped after a slow answer too, and is free at once after a failure or new text',async t=>{
 const s=await start(t),{f,card}=s;await s.show('diapers');const tap=async()=>{s.tap(at(card,'addDiapersBtn'));await wait();};
 const release=s.hold();await tap();await f.advance(2500);await tap();release();await wait();await f.advance(300);await tap();
 assert.equal(s.kept.diapers.length,1,'pressed again during the save and just after it');
 await f.advance(1100);s.refuse=/add/;await tap();s.refuse=null;await f.advance(100);await tap();assert.equal(s.kept.diapers.length,2,'a retry right after a refusal');
 at(card,'diapersNotes').value='second child';at(card,'diapersNotes').dispatchEvent(new f.w.Event('input',{bubbles:true,composed:true}));await tap();assert.equal(s.kept.diapers.length,3,'new text is a new intent');
});

test('ordinary buttons keep up with quick fingers',async t=>{
 const s=await start(t),{card}=s;for(let i=0;i<50;i++)s.kept.diapers.push({id:'r'+i,type:'wet',time:'10:00',timestamp:s.f.w.Date.now()-i*60000});
 await card._loadBackendData();await s.show('history');const older=at(card,'historyOlder');s.tap(older);s.tap(older,0,0,2);assert.equal(card._getHistoryState().page,3);
});

test('sleep and feeding timers: two presses start once, a later press stops',async t=>{
 const s=await start(t),{f,card}=s;await s.show('sleep');
 s.place(at(card,'startSleepBtn'),0,100);at(card,'startSleepBtn').focus();s.tap(at(card,'startSleepBtn'),50,120);await wait();
 s.place(at(card,'startSleepBtn'),0,0,0,0);s.place(at(card,'stopSleepBtn'),0,100);await f.advance(200);s.tap(at(card,'stopSleepBtn'),50,120);await wait();
 assert.deepEqual(s.calls,['timer_start'],'Stop took the place of Start under the finger');assert.equal(focus(card)?.id,'stopSleepBtn');
 s.enter();await wait();assert.equal(s.calls.length,1,'the key follows the focus, and is dropped as well');
 await f.advance(1100);s.enter();await wait();assert.deepEqual(s.calls,['timer_start','timer_stop']);assert.equal(focus(card)?.id,'startSleepBtn');
 await s.show('feeding');const left=card.shadowRoot.querySelector('.bf-breast-btn[data-side=left]');s.tap(left);await wait();await f.advance(300);s.tap(left);await wait();
 assert.equal(s.calls.at(-1),'timer_start');await f.advance(1100);s.tap(left);await wait();assert.equal(s.calls.at(-1),'timer_stop');
});

test('Compact: a held Enter on a quick button saves nothing, on a choice once',async t=>{
 const s=await start(t,[{variant:'compact'}]),{f,card}=s,quick=()=>card.shadowRoot.querySelector('[data-baby-quick="diapers"]');
 quick().focus();await s.holdEnter();assert.equal(s.kept.diapers.length,0);assert.equal(focus(card)?.dataset.babyQuickChoice,'wet');
 await s.holdEnter();assert.equal(s.kept.diapers.length,1);assert.equal(focus(card),quick());
 const sleep=card.shadowRoot.querySelector('[data-baby-quick="sleep"]');await f.advance(1100);s.tap(sleep);await wait();await f.advance(300);s.tap(sleep);await wait();assert.deepEqual(s.calls.filter(x=>/timer/.test(x)),['timer_start']);
});

test('Tile: the second tap on a side does not open the diary, and + stays with the focus',async t=>{
 const s=await start(t,[{variant:'tile'}]),{f,card}=s,q=sel=>card.shadowRoot.querySelector(sel);
 s.tap(q('[data-baby-quick="feeding"]'));await f.advance(300);const left=q('[data-baby-quick-choice="left"]');s.place(left,5,5,44);s.tap(left,20,20);await wait();
 let opened=0;card._openDiaryV53=()=>{opened++;};s.place(q('[data-baby-open]'),5,5,300);await f.advance(70);s.tap(q('[data-baby-open]'),20,20);await f.advance(250);s.tap(q('[data-baby-open]'),24,18);
 assert.equal(opened,0);assert.deepEqual(s.calls,['timer_start']);
 assert.equal(focus(card),q('[data-baby-quick="feeding"]'));assert.ok(q('[data-baby-toast][data-open]'));assert.ok(!rules(q('.baby-tile-add'),'display').includes('none'),'+ is not hidden by the message');
 await f.advance(1100);s.tap(q('[data-baby-open]'),20,20);assert.equal(opened,1);
});

for(const [name,{button}] of Object.entries(FORMS))test(`${name}: the focus goes back to the button after Undo, Close and the end of the message`,async t=>{
 const s=await start(t),{f,card}=s;await s.show(name);
 const save=async()=>{await f.advance(1100);s.fill(name);at(card,button).focus();s.enter();await wait();assert.ok(bar(card));return bar(card).querySelectorAll('button');};
 let [undo]=await save();undo.focus();const release=s.hold();s.enter();await wait();assert.equal(focus(card),undo,'stays there while Undo is under way');release();await wait();
 assert.equal(bar(card),null);assert.equal(focus(card)?.id,button);s.fill(name);s.enter();await wait();assert.equal(s.kept[name].length,0,'a second Enter does not save again');
 let [,close]=await save();close.focus();s.enter();assert.equal(focus(card)?.id,button);
 [undo]=await save();undo.focus();await f.advance(31000);assert.equal(bar(card),null);assert.equal(focus(card)?.id,button);
});

test('a refused Undo and a redraw keep the focus on Undo; a focus elsewhere is never taken',async t=>{
 const s=await start(t),{f,card}=s;await s.show('diapers');s.tap(at(card,'addDiapersBtn'));await wait();
 s.refuse=/delete/;bar(card).querySelector('button').focus();s.enter();await wait();assert.match(bar(card).textContent,/not confirmed/);assert.equal(focus(card),bar(card).querySelector('button'));
 card._lastHtml='';card.renderCard();assert.equal(focus(card),bar(card).querySelector('button'));
 s.refuse=null;const other=f.w.document.createElement('button');f.w.document.body.append(other);await f.advance(1100);bar(card).querySelector('button').click();other.focus();await wait();
 assert.equal(bar(card),null);assert.equal(f.w.document.activeElement,other);card._lastHtml='';card.renderCard();assert.equal(f.w.document.activeElement,other);
});

test('a redraw keeps the focus on any control; what is gone leaves it on the active tab',async t=>{
 const s=await start(t),{card}=s;await s.show('sleep');
 for(const id of ['startSleepBtn','addSleepBtn']){at(card,id).focus();card._lastHtml='';card.renderCard();assert.equal(focus(card)?.id,id);}
 const gone=s.f.w.document.createElement('button');gone.id='gone';card.shadowRoot.append(gone);gone.focus();card._lastHtml='';card.renderCard();assert.equal(focus(card)?.dataset.tab,'sleep');
});

test('the message with Undo stands under its button in the form and on top of other tabs',async t=>{
 const s=await start(t),{card}=s;
 for(const [name,{button}] of Object.entries(FORMS)){
  await s.show(name);await s.f.advance(1100);s.fill(name);s.tap(at(card,button));await wait();
  const add=at(card,button);assert.equal(bar(card).previousElementSibling,add.closest('.button-group')||add,name);assert.notEqual(bar(card).style.position,'fixed');
 }
 await s.f.tab('history');assert.equal(bar(card).parentElement,card.shadowRoot.querySelector('.card-header'));assert.equal(rules(bar(card),'position').at(-1),'absolute','nothing moves under the finger');
 await s.f.tab('growth');assert.equal(bar(card).previousElementSibling,at(card,'addGrowthBtn').parentElement);
});

test('the diary dialog: Close has its own row, and a held Enter does not close it',async t=>{
 const s=await start(t,[{variant:'tile'}]),{f,card}=s,{HTMLDialogElement}=f.w;HTMLDialogElement.prototype.showModal??=function(){this.open=true;};HTMLDialogElement.prototype.close??=function(){this.open=false;};
 card.shadowRoot.querySelector('[data-baby-open]').click();await wait();const dialog=f.w.document.querySelector('dialog[data-baby-diary]'),close=dialog.querySelector('[data-baby-close]'),style=f.w.getComputedStyle(close);
 assert.equal(style.float||'none','none');assert.equal(style.display,'block');
 assert.equal(close.dispatchEvent(new f.w.KeyboardEvent('keydown',{key:'Enter',repeat:true,bubbles:true,cancelable:true})),false);
});

test('every button that is off looks off, in the full card and in the small ones',async t=>{
 const off=button=>rules(button,'opacity').some(x=>Number(x)<.7)&&rules(button,'cursor').includes('not-allowed');
 const s=await start(t,[{},{variant:'compact'}],{before:server=>{for(const x of Object.values(server.features))x.execute=false;}});
 for(const name of Object.keys(FORMS)){await s.show(name);const buttons=[...at(s.card,name+'-tab').querySelectorAll('button:disabled')];assert.ok(buttons.length,name);for(const button of buttons)assert.ok(off(button),button.id||button.textContent);}
 for(const button of s.f.cards[1].shadowRoot.querySelectorAll('[data-baby-quick]'))assert.ok(off(button));
});

test("today's lactation counts amounts saved as text and names the ones it cannot read",async t=>{
 const s=await start(t),{card}=s,now=s.f.w.Date.now();
 [60,'80 ml','12,5ml','40','',undefined,0].forEach((amount,i)=>s.kept.lactation.push({id:'l'+i,type:'pump',side:'left',time:'09:00',timestamp:now-60000,amount}));
 await card._loadBackendData();const total=()=>at(card,'lactationTotalMl').textContent,label=()=>at(card,'lactationTotalMl').nextElementSibling.textContent;
 assert.equal(total(),'192.5');assert.equal(label(),'ml today');
 s.kept.lactation.push({id:'x',type:'pump',side:'left',time:'09:00',timestamp:now-60000,amount:'a lot'});await card._loadBackendData();
 assert.equal(total(),'192.5');assert.equal(label(),'ml today · unreadable amounts: 1');
});

test('layout rules for Settings and History',()=>{
 const card=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
 assert.match(card,/\.tip-banner \{[^}]*margin: 16px 0;/,'Getting started does not touch the frame above it');
 assert.match(card,/\[data-baby-dashboard-footer\]\{[^}]*align-items:end/);assert.match(card,/\[data-baby-dashboard-footer\] label\{[^}]*margin:0\}/);
 assert.match(card,/\[data-baby-dashboard-footer\] select,\[data-baby-dashboard-footer\] button\{[^}]*border:1px solid var\(--secondary-text-color,#666\)!important/,'the dark theme does not fade the field');
 assert.match(card,/\.history-type label \{[^}]*margin:0; flex:1 1 190px;/);assert.match(card,/\.history-controls > \.history-type \{[^}]*align-items:end/);
});

test("the focus comes back also when Home Assistant's ha-card shows its content a moment later",async t=>{
 const s=await start(t),{f,card}=s,{HTMLElement}=f.w,focusNow=HTMLElement.prototype.focus;
 f.w.customElements.define('ha-card',class extends HTMLElement{constructor(){super();this.updateComplete=Promise.resolve().then(()=>{this.shown=true;});}});
 HTMLElement.prototype.focus=function(...x){const box=this.closest('ha-card');if(!box||box.shown)focusNow.apply(this,x);};
 card._lastHtml='';card.renderCard();await wait();const tab=name=>card.shadowRoot.querySelector(`.tab-button[data-tab="${name}"]`);
 for(const name of ['sleep','history','config','diapers']){tab(name).focus();s.enter();await wait();await wait();assert.equal(focus(card),tab(name),name);}
 const other=f.w.document.createElement('button');f.w.document.body.append(other);tab('diapers').focus();card._lastHtml='';card.renderCard();other.focus();await wait();assert.equal(f.w.document.activeElement,other,'not taken from elsewhere');
});

for(const native of [true,false])test(`a window ${native?'opened by Home Assistant outside the card':'without the dialogs of Home Assistant'}: a held Enter does not press its Cancel, a second tap does not reach its buttons`,async t=>{
 const s=await start(t),{f,card}=s,doc=f.w.document;installDialog(f.w);f.hass.user.is_admin=true;
 if(native){const ha=doc.createElement('home-assistant');ha.provideHass=()=>{};doc.body.append(ha);ha.append(card);
  ha.addEventListener('show-dialog',e=>{const box=doc.createElement(e.detail.dialogTag);box.hass=f.hass;box.showDialog(e.detail.dialogParams);doc.body.append(box);box.addEventListener('dialog-closed',()=>box.remove());});}
 await wait();card._lastHtml='';card.renderCard();await wait();
 const opener=()=>card.shadowRoot.querySelector('[data-baby-dashboard-add]'),dialog=()=>doc.querySelector('dialog[data-ha-tools-placement]')||card.shadowRoot.querySelector('dialog[data-ha-tools-placement]');
 const active=()=>{let node=doc.activeElement;while(node?.shadowRoot?.activeElement)node=node.shadowRoot.activeElement;return node;};
 const key=(repeat=false)=>{const node=active();if(node.dispatchEvent(new f.w.KeyboardEvent('keydown',{key:'Enter',repeat,bubbles:true,composed:true,cancelable:true})))node.click();};
 opener().focus();key();await wait();const cancel=dialog().querySelector('[data-cancel]');assert.equal(active(),cancel,'the window starts on Cancel');
 for(let i=0;i<30;i++){key(true);await f.advance(33);}assert.ok(cancel.isConnected&&dialog()?.open,'held Enter');assert.equal(card.shadowRoot.contains(dialog()),!native);
 key();await wait();assert.equal(dialog(),null,'Enter pressed again closes it');
 await f.advance(1100);opener().focus();assert.equal(active(),opener(),'back');key();await wait();assert.ok(dialog()?.open,'opened again');await f.advance(250);key();await wait();assert.ok(dialog()?.open,'a second Enter 250 ms later');
 await f.advance(1100);s.tap(dialog().querySelector('[data-cancel]'),0,0);await wait();assert.equal(dialog(),null);
 await f.advance(1100);s.place(opener(),0,100);s.tap(opener(),50,120);await wait();await f.advance(250);
 s.tap(dialog().querySelector('[data-cancel]'),50,120);await wait();assert.ok(dialog()?.open,'a second tap at the same place');
 s.tap(dialog().querySelector('[data-cancel]'),50,400);await wait();assert.equal(dialog(),null,'a tap elsewhere works at once');
 if(!native)card._dashboardPlacementV53=null;
});

test('the export window has the same guard',async t=>{
 const s=await start(t),{f,card}=s;installDialog(f.w);const button=card.shadowRoot.querySelector('#exportBtn');assert.ok(button,'export button');
 s.place(button,0,100);s.tap(button,50,120);await wait();const box=card.shadowRoot.querySelector('div[data-ha-tools-export]');assert.ok(box?.shadowRoot,'open');
 const cancel=box.shadowRoot.querySelector('[data-export="cancel"]');await f.advance(250);s.tap(cancel,50,120);await wait();assert.ok(box.isConnected,'a second tap at the same place');
 const secret=box.shadowRoot.querySelector('[data-export="private"]');s.tap(secret,50,120);assert.equal(secret.checked,false,'private fields are not included by accident');s.tap(secret,50,400);assert.equal(secret.checked,true,'a tap on the field itself works at once');
 await f.advance(600);s.tap(cancel,50,120);await wait();assert.equal(box.isConnected,false);
});

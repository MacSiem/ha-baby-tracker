"use strict";
// 5.4.5: an open card after a Home Assistant restart, an integration reload and
// a change of the user's own permissions. The connection follows
// home-assistant-js-websocket: a reconnect repeats a subscription unless it was
// opened with { resubscribe: false }, and a rejected repeat is lost silently.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const wait=async()=>{for(let i=0;i<4;i++){await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,2));}};
const CATEGORIES=['feeding','lactation','diapers','sleep','growth','bf_sessions'];
const unknown=()=>{throw Object.assign(Error('Unknown command.'),{code:'unknown_command'});};

async function open(t,{cards=1}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.console.warn=w.console.debug=()=>{};
 let now=Date.parse('2026-12-23T10:00:00Z'),next=1;const timers=new Map(),set=w.setTimeout.bind(w),clear=w.clearTimeout.bind(w);w.Date.now=()=>now;
 w.setTimeout=(fn,ms=0,...args)=>{if(ms<1000)return set(fn,ms,...args);const id='t'+next++;timers.set(id,{at:now+ms,fn});return id;};
 w.clearTimeout=id=>{if(!timers.delete(id))clear(id);};
 let hidden=false;Object.defineProperty(w.document,'visibilityState',{get:()=>hidden?'hidden':'visible'});
 w.eval(source);
 const server={registered:true,loaded:true,state:'RUNNING',live:new Set(),log:[],store:Object.fromEntries(CATEGORIES.map(c=>[c,[]])),features:Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]))};
 let subs=[],gate=null;
 const send=async callback=>{const socket=connection.socket;server.log.push('subscribe');if(!server.registered)unknown();server.live.add(callback);if(gate)await gate;if(socket!==connection.socket)throw 3;};
 const connection=Object.assign(new w.EventTarget(),{connected:true,socket:{readyState:1},subscribeMessage:async(callback,message,options)=>{
  assert.equal(message.type,'ha_baby_tracker/subscribe');const wire=event=>callback(event),socket=connection.socket;await send(wire);if(options?.resubscribe!==false)subs.push(wire);
  return async()=>{server.unsubscribed=(server.unsubscribed||0)+1;if(connection.socket===socket)server.live.delete(wire);subs=subs.filter(s=>s!==wire);};}});
 const callWS=async r=>{
  if(r.type==='get_config')return {state:server.state,components:server.registered?['ha_baby_tracker']:[]};
  server.log.push(r.type.split('/')[1]);if(!server.registered)unknown();
  if(r.type.endsWith('list_children'))return {version:'5.4.5',children:server.loaded?[{entry_id:'a',name:'Ala',date_of_birth:'2026-01-01',capabilities:{revision:0,can_manage:false,features:structuredClone(server.features)}}]:[]};
  if(!server.loaded||!server.features[r.category==='bf_sessions'?'feeding':r.category].read)throw Object.assign(Error('no'),{code:'unauthorized'});
  return {entry_id:'a',category:r.category,data:structuredClone(server.store[r.category]),running_timers:{sleep:null,bf:null}};};
 const hass={states:{},themes:{},config:{time_zone:'UTC'},language:'en',locale:{language:'en',time_format:'24'},user:{id:'parent',is_admin:false,is_active:true},connection,callWS};
 const list=Array.from({length:cards},()=>{const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({show_help:false,show_support:false});card.hass=hass;return card;});
 const f={w,server,hass,cards:list,card:list[0],timers,
  status:(card=list[0])=>card.shadowRoot.getElementById('historyStatus').textContent.trim(),
  take(){const counts={};for(const name of server.log.splice(0))counts[name]=(counts[name]||0)+1;return counts;},
  hold(){let release;gate=new Promise(r=>{release=r;});return()=>{gate=null;release();};},
  async advance(ms){const end=now+ms;for(;;){const due=[...timers].filter(([,v])=>v.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];if(!due)break;timers.delete(due[0]);now=due[1].at;due[1].fn();await wait();}now=end;await wait();},
  drop(){server.live.clear();connection.connected=false;connection.socket=null;connection.dispatchEvent(new w.Event('disconnected'));},
  reconnect(){connection.connected=true;connection.socket={readyState:1};for(const s of subs)send(s).catch(()=>{});connection.dispatchEvent(new w.Event('ready'));},
  async show(value){hidden=!value;w.document.dispatchEvent(new w.Event('visibilitychange'));await wait();},
  async add(){server.store.diapers.push({id:'r'+server.store.diapers.length,type:'wet',time:'10:00',timestamp:now-60000});for(const s of [...server.live])s({data:{entry_id:'a',category:'diapers'}});await wait();},
  async tab(name){list[0].shadowRoot.querySelector(`[data-tab="${name}"]`).click();await wait();}};
 t.after(()=>{list.forEach(card=>card.remove());w.close();});await wait();return f;
}

test('after a restart the card reconnects by itself although the repeated subscription was rejected',async t=>{
 const f=await open(t);await f.add();assert.match(f.status(),/Entries: 1\./);assert.equal(f.server.live.size,1);
 f.server.registered=false;f.drop();await wait();f.take();f.reconnect();await wait();
 assert.deepEqual(f.take(),{subscribe:1,get_data:6});assert.match(f.status(),/unconfirmed/);
 // One small request after 3, 5 and 10 s, then every 30 s.
 for(const seconds of [3,5,10,30,30]){await f.advance(seconds*1000-1);assert.deepEqual(f.take(),{},seconds+' s');await f.advance(1);assert.deepEqual(f.take(),{list_children:1},seconds+' s');}
 f.server.registered=true;f.server.store.diapers.push({id:'offline',type:'wet',timestamp:Date.parse('2026-12-23T09:00:00Z')});
 await f.advance(30000);assert.deepEqual(f.take(),{list_children:1,subscribe:1,get_data:6});
 assert.match(f.status(),/Entries: 2\./);assert.equal(f.server.live.size,1);
 await f.add();assert.deepEqual(f.take(),{get_data:1});assert.match(f.status(),/Entries: 3\./);
 for(const tab of ['diapers','sleep','history'])await f.tab(tab);
 await f.advance(600000);assert.deepEqual(f.take(),{},'no more retries, tabs read nothing');
});

test('an ordinary reconnect keeps one subscription for each card',async t=>{
 const f=await open(t,{cards:3});assert.equal(f.server.live.size,3);
 for(let i=0;i<3;i++){f.drop();await wait();f.take();f.reconnect();await wait();assert.deepEqual(f.take(),{subscribe:3,get_data:18});assert.equal(f.server.live.size,3);}
 f.take();await f.add();assert.deepEqual(f.take(),{get_data:3});for(const card of f.cards)assert.match(f.status(card),/Entries: 1\./);
 f.cards[1].remove();await wait();assert.equal(f.server.live.size,2);
});

test('a subscription that opens after the card was removed or reconnected is closed',async t=>{
 const f=await open(t);f.card.remove();await wait();assert.equal(f.server.live.size,0);
 let release=f.hold();f.w.document.body.append(f.card);await wait();f.card.remove();release();await wait();
 assert.equal(f.server.live.size,0);assert.equal(f.card._backendUnsubEvents,null);
 // Removed and added again while the first one is still opening.
 release=f.hold();f.w.document.body.append(f.card);await wait();f.card.remove();f.w.document.body.append(f.card);await wait();release();await wait();
 assert.equal(f.server.live.size,1);f.take();await f.add();assert.deepEqual(f.take(),{get_data:1});
 // A second read while a subscription is opening waits for the same one; an old one is ignored.
 const old=[...f.server.live];release=f.hold();f.drop();f.take();f.reconnect();await wait();f.card._loadBackendData();await wait();assert.equal(f.take().subscribe,1);release();await wait();f.take();
 for(const s of old)s({data:{entry_id:'a',category:'diapers'}});await wait();assert.deepEqual(f.take(),{});
 // The connection is lost while a subscription is opening.
 release=f.hold();f.drop();f.reconnect();await wait();f.drop();f.reconnect();release();await wait();
 assert.equal(f.server.live.size,1);f.take();await f.add();assert.deepEqual(f.take(),{get_data:1});assert.match(f.status(),/Entries: 2\./);
});

test('a reload of the integration keeps the child, and a failed read is repeated',async t=>{
 const f=await open(t);await f.add();f.server.loaded=false;f.take();
 f.card._loadBackendData();await wait();assert.match(f.status(),/unconfirmed/);assert.deepEqual(f.take(),{get_data:6});
 await f.advance(3000);assert.deepEqual(f.take(),{list_children:1});assert.equal(f.card.babies[0].entry_id,'a');
 f.server.loaded=true;await f.advance(5000);
 // The server listener outlives the reload, so the subscription is not repeated.
 assert.deepEqual(f.take(),{list_children:1,get_data:6});assert.equal(f.server.live.size,1);assert.match(f.status(),/Entries: 1\./);
 await f.add();assert.match(f.status(),/Entries: 2\./);
 // After a success the next failure starts again at 3 s.
 f.server.loaded=false;f.card._loadBackendData();await wait();f.server.loaded=true;f.take();await f.advance(3000);assert.deepEqual(f.take(),{list_children:1,get_data:6});
});

test('a child that stays away is removed only when Home Assistant has started',async t=>{
 const f=await open(t);f.server.loaded=false;f.server.state='STARTING';f.card._loadBackendData();await wait();
 await f.advance(200000);assert.equal(f.card.babies.length,1);
 f.server.state='RUNNING';await f.advance(30000);assert.equal(f.card.babies.length,0);
});

test('a read that works without a subscription keeps trying to subscribe',async t=>{
 const f=await open(t);const subscribe=f.hass.connection.subscribeMessage;f.hass.connection.subscribeMessage=async()=>unknown();
 f.drop();f.reconnect();await wait();assert.match(f.status(),/Entries: 0\./);assert.equal(f.timers.size>0,true);
 f.hass.connection.subscribeMessage=subscribe;await f.advance(3000);assert.equal(f.server.live.size,1);await f.add();assert.match(f.status(),/Entries: 1\./);
});

test('a hidden card asks nothing and asks at once when it is shown again',async t=>{
 const f=await open(t);f.server.registered=false;f.drop();f.reconnect();await wait();await f.show(false);f.take();
 await f.advance(120000);assert.deepEqual(f.take(),{});
 f.card._loadBackendData();await wait();f.take();await f.advance(120000);assert.deepEqual(f.take(),{},'a failed read while hidden');
 f.server.registered=true;await f.show(true);assert.deepEqual(f.take(),{list_children:1,subscribe:1,get_data:6});assert.match(f.status(),/Entries: 0\./);
});

test('changed permissions are found once after five minutes out of sight, never by hass updates',async t=>{
 const f=await open(t);await f.add();f.take();
 f.server.features.diapers={visible:true,read:false,execute:false};
 for(let i=0;i<50;i++)f.card.hass={...f.hass,states:{x:{state:String(i)}}};await wait();
 await f.show(false);await f.advance(299000);await f.show(true);assert.deepEqual(f.take(),{},'short absence');
 await f.show(false);await f.advance(300000);await f.show(true);
 assert.deepEqual(f.take(),{list_children:2,get_data:5});assert.match(f.status(),/Entries: 0\./);assert.equal(f.server.live.size,1);
 await f.show(false);await f.advance(300000);await f.show(true);assert.deepEqual(f.take(),{list_children:1},'nothing changed');
 // The same after the view with the card was left for longer.
 f.card.remove();f.server.features.diapers={visible:true,read:true,execute:true};await f.advance(300000);f.w.document.body.append(f.card);await wait();
 assert.match(f.status(),/Entries: 1\./);assert.equal(f.server.live.size,1);
});

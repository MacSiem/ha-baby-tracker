"use strict";
// An open card with a server, a clock and a visibility the test controls.
// The connection follows home-assistant-js-websocket: a reconnect repeats a
// subscription unless it was opened with { resubscribe: false }, and a rejected
// repeat is lost silently.
const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const wait=async()=>{for(let i=0;i<4;i++){await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,2));}};
const CATEGORIES=['feeding','lactation','diapers','sleep','growth','bf_sessions'];
const unknown=()=>{throw Object.assign(Error('Unknown command.'),{code:'unknown_command'});};
const refuse=code=>{throw Object.assign(Error('no'),{code});};

async function open(t,{cards=1,kids=['a'],cfg=[],components,before}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.console.warn=w.console.debug=()=>{};
 let now=Date.parse('2026-12-23T10:00:00Z'),next=1;const timers=new Map(),set=w.setTimeout.bind(w),clear=w.clearTimeout.bind(w);w.Date.now=()=>now;
 // One clock: events and performance.now() run with it, so two presses are as far apart as the test says.
 Object.defineProperty(w.performance,'now',{value:()=>now});Object.defineProperty(w.Event.prototype,'timeStamp',{get:()=>now});
 w.setTimeout=(fn,ms=0,...args)=>{if(ms<1000)return set(fn,ms,...args);const id='t'+next++;timers.set(id,{at:now+ms,fn});return id;};
 w.clearTimeout=id=>{if(!timers.delete(id))clear(id);};
 let hidden=false;Object.defineProperty(w.document,'visibilityState',{get:()=>hidden?'hidden':'visible'});
 w.eval(source);
 // kids: loaded and allowed; denied: loaded, but refused to this user.
 const server={registered:true,loaded:true,kids,denied:[],state:'RUNNING',live:new Set(),log:[],store:Object.fromEntries(CATEGORIES.map(c=>[c,[]])),features:Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]))};
 before?.(server);
 let subs=[],gate=null;
 const send=async callback=>{const socket=connection.socket;server.log.push('subscribe');if(!server.registered)unknown();server.live.add(callback);if(gate)await gate;if(socket!==connection.socket)throw 3;};
 const connection=Object.assign(new w.EventTarget(),{connected:true,socket:{readyState:1},subscribeMessage:async(callback,message,options)=>{
  assert.equal(message.type,'ha_baby_tracker/subscribe');const wire=event=>callback(event),socket=connection.socket;await send(wire);if(options?.resubscribe!==false)subs.push(wire);
  return async()=>{server.unsubscribed=(server.unsubscribed||0)+1;if(connection.socket===socket)server.live.delete(wire);subs=subs.filter(s=>s!==wire);};}});
 const callWS=async r=>{
  if(r.type==='get_config')return {state:server.state,components:server.registered?['ha_baby_tracker']:[]};
  server.log.push(r.type.split('/')[1]);if(!server.registered)unknown();
  if(r.type.endsWith('list_children'))return {version:'5.4.5',...(server.unreadable?{unreadable:server.unreadable}:{}),children:(server.loaded?server.kids:[]).map(id=>({entry_id:id,name:id==='a'?'Ala':'Ola',date_of_birth:'2026-01-01',capabilities:{revision:0,can_manage:false,features:structuredClone(server.features)}}))};
  if(server.denied.includes(r.entry_id))refuse('unauthorized');if(!server.loaded||!server.kids.includes(r.entry_id))refuse('invalid_payload');
  if(!r.type.endsWith('get_data'))return server.write(r);
  if(!server.features[r.category==='bf_sessions'?'feeding':r.category].read)refuse('unauthorized');
  return {entry_id:r.entry_id,category:r.category,data:structuredClone(server.store[r.category]),running_timers:{sleep:null,bf:null}};};
 const hass={states:{},themes:{},config:{time_zone:'UTC',...(components?{components}:{})},language:'en',locale:{language:'en',time_format:'24'},user:{id:'parent',is_admin:false,is_active:true},connection,callWS};
 const list=Array.from({length:cards},(_,i)=>{const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({show_help:false,show_support:false,...cfg[i]});card.hass=hass;return card;});
 const f={w,server,hass,cards:list,card:list[0],timers,
  status:(card=list[0])=>card.shadowRoot.getElementById('historyStatus').textContent.trim(),
  take(){const counts={};for(const name of server.log.splice(0))counts[name]=(counts[name]||0)+1;return counts;},
  hold(){let release;gate=new Promise(r=>{release=r;});return()=>{gate=null;release();};},
  async advance(ms){const end=now+ms;for(;;){const due=[...timers].filter(([,v])=>v.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];if(!due)break;timers.delete(due[0]);now=due[1].at;due[1].fn();await wait();}now=end;await wait();},
  drop(){server.live.clear();connection.connected=false;connection.socket=null;connection.dispatchEvent(new w.Event('disconnected'));},
  reconnect(){connection.connected=true;connection.socket={readyState:1};for(const s of subs)send(s).catch(()=>{});connection.dispatchEvent(new w.Event('ready'));},
  async show(value){hidden=!value;w.document.dispatchEvent(new w.Event('visibilitychange'));await wait();},
  async add(){server.store.diapers.push({id:'r'+server.store.diapers.length,type:'wet',time:'10:00',timestamp:now-60000});for(const s of [...server.live])s({data:{entry_id:'a',category:'diapers'}});await wait();},
  // The integration fires this for saved access rules and for a child that was loaded, disabled or removed.
  async notice(){for(const s of [...server.live])s({data:{category:'access_policy'}});await wait();},
  kids:(card=list[0])=>Array.from(card.babies,b=>b.entry_id),
  records:(card=list[0])=>[...card.diapersData.values()].flat().length,
  field:(id='feedingNotes')=>list[0].shadowRoot.getElementById(id),
  async tab(name){list[0].shadowRoot.querySelector(`[data-tab="${name}"]`).click();await wait();}};
 t.after(()=>{list.forEach(card=>card.remove());w.close();});await wait();return f;
}

module.exports={open,wait,unknown,refuse};

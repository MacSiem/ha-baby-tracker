"use strict";
// 5.4.5: a diary close to the 10 000-record limit. These tests count work
// (formatters, records read, server reads), never time.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const {buildBabyRhythmV53}=require('../shared/ha-baby-rhythm.js');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const wait=async()=>{for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,5));for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));};
const CATEGORIES=['feeding','lactation','diapers','sleep','growth','bf_sessions'];
const NOW=Date.parse('2026-10-26T10:00:00Z'); // the day after the autumn clock change
const record=(category,i,n)=>{
 const at=NOW-(n-i)*41*60000,id=category+i,day=new Date(at).toISOString().slice(0,10);
 return {feeding:{id,type:['bottle','breast'][i%2],amount:'60 ml',time:'10:00',notes:'',timestamp:at},
  lactation:{id,type:['pump','breastfeed'][i%2],side:'left',duration:9,amount:30,ts:at},
  diapers:{id,type:['wet','dirty','both'][i%3],time:'10:00',notes:'',timestamp:at},
  sleep:{id,startTime:at,endTime:at+1800000,duration:30,timestamp:at},
  growth:{id,type:['weight','height'][i%2],date:day,value:4+i/n,timestamp:at},
  bf_sessions:{id,side:'right',duration:400,timestamp:at}}[category];
};
const diary=n=>Object.fromEntries(CATEGORIES.map(c=>[c,Array.from({length:n},(_,i)=>record(c,i,n))]));

async function open(t,{store={a:diary(40),b:diary(3)},hass={},now=NOW,denied=[]}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;
 const work={formatters:0,reads:0,compared:0,models:0};const clock={now};w.Date.now=()=>clock.now;
 w.eval(`(()=>{const D=Date,now=Date.now;window.Date=class extends D{constructor(...a){a.length?super(...a):super(now());}static now(){return now();}};})()`);
 w.__made=()=>{work.formatters++;};
 w.eval(`for(const k of ['DateTimeFormat','NumberFormat'])Intl[k]=new Proxy(Intl[k],{construct(target,args){window.__made();return Reflect.construct(target,args);},apply(target,self,args){window.__made();return Reflect.apply(target,self,args);}});`);
 w.eval(source);w.console.warn=()=>{};
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:!denied.includes(k),execute:true}]));
 const server={calls:[],features,gate:null,fail:false,timers:{sleep:null,bf:null}};let push;
 const base={states:{},themes:{},config:{time_zone:'Europe/Warsaw'},language:'en',locale:{language:'en',time_format:'24',first_weekday:'monday'},user:{id:'parent',is_admin:false,is_active:true},
  connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async cb=>{push=cb;return()=>{};}}),callWS:async r=>{
   if(r.type==='get_config')return {state:'RUNNING',components:['ha_baby_tracker']};
   if(r.type==='ha_baby_tracker/list_children')return {children:['a','b'].map(id=>({entry_id:id,name:id==='a'?'Ala':'Ola',date_of_birth:'2026-01-01',capabilities:{revision:0,can_manage:false,features:structuredClone(server.features)}})),version:'5.4.5'};
   assert.equal(r.type,'ha_baby_tracker/get_data');server.calls.push(r.category);
   const reply={entry_id:r.entry_id,category:r.category,data:structuredClone(store[r.entry_id][r.category]),running_timers:structuredClone(server.timers)};
   if(server.gate)await server.gate;if(server.fail)throw Error('offline');return reply;}};
 const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({show_help:false,show_support:false});
 const proto=Object.getPrototypeOf(card);
 for(const [name,key] of [['_readRecordTimeV545','reads'],['_compareHistoryRowsV53','compared'],['_rhythmModelV53','models']]){const own=proto[name];if(own)card[name]=function(...args){work[key]++;return own.apply(this,args);};}
 t.after(()=>{card.remove();w.close();});
 const f={w,card,work,server,store,clock,base:{...base,...hass,config:{...base.config,...hass.config},locale:{...base.locale,...hass.locale}},push:(category,entry_id='a')=>push({data:{entry_id,category}}),
  reset(){for(const key in work)work[key]=0;server.calls.length=0;},
  shown:()=>['feedingList','lactationList','lactationSessionCount','diapersLis','wetCount','dirtyCount','sleepList','totalSleep','bfSessionsList','growthCharts','growthList','weeklyStats','historyStatus','historyType','historyPageInfo','historyResults'].map(id=>id+': '+card.shadowRoot.getElementById(id)?.innerHTML).join('\n')};
 card.hass=f.base;await wait();return f;
}

test('the number of formatters does not grow with the diary',async t=>{
 const made=[];
 for(const n of [60,1500]){const f=await open(t,{store:{a:diary(n),b:diary(1)}});
  assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,new RegExp('Entries: '+n*6));
  const opened=f.work.formatters;f.reset();
  f.card.shadowRoot.querySelector('[data-tab="history"]').click();await wait();
  made.push([opened,f.work.formatters]);}
 // 9000 records span 43 days: at most one short and one long label per day.
 for(const i of [0,1])assert.ok(made[1][i]<=made[0][i]+2*43+20,JSON.stringify(made));
});

test('each saved record is dated once; an unchanged diary is not read or sorted again',async t=>{
 const n=300,f=await open(t,{store:{a:diary(n),b:diary(1)}});
 assert.ok(f.work.reads<=n*5+20,String(f.work.reads)); // growth uses its own date
 f.reset();f.card.updateAllDisplays();f.card.shadowRoot.querySelector('[data-tab="sleep"]').click();await wait();
 assert.equal(f.work.reads,0);assert.equal(f.work.compared,0);assert.equal(f.server.calls.length,0);
 // One changed category: only its records are dated again.
 f.store.a.diapers.push({...record('diapers',1,2),id:'new'});f.push('diapers');await wait();
 assert.deepEqual(f.server.calls,['diapers']);assert.ok(f.work.reads<=n+1,String(f.work.reads));
 assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,new RegExp('Entries: '+(n*6+1)));
});

test('Home Assistant updates and timer ticks do not process the diary',async t=>{
 const f=await open(t,{store:{a:diary(200),b:diary(1)}});
 f.reset();f.server.timers={sleep:{startTime:NOW-60000},bf:{startTime:NOW-60000,side:'left'}};f.push('running_timers');await wait();
 assert.equal(f.server.calls.length,1,'one short read carries the timers');assert.ok(f.card.sleepTimer&&f.card._bfTimer);
 f.reset();
 for(let i=0;i<50;i++){f.card.hass={...f.base,states:{'sensor.x':{state:String(i)}}};f.clock.now+=1000;f.card.updateSleepTimerDisplay();f.card.updateBreastfeedingDisplay();}
 await wait();
 assert.deepEqual([f.work.reads,f.work.compared,f.work.models,f.server.calls.length],[0,0,0,0]);
 assert.equal(f.card.shadowRoot.getElementById('sleepTimerDisplay').textContent,'00:01:50');
});

// After every kind of change the card must show what a newly opened card shows.
const same=async(t,f,options,label)=>{const fresh=await open(t,options);assert.equal(f.shown(),fresh.shown(),label);};
test('remembered results follow the data, child, zone, language, clock format, day and permissions',async t=>{
 const store={a:diary(60),b:diary(4)},f=await open(t,{store});const seen=new Set([f.shown()]);
 const step=async(label,options)=>{await wait();const shown=f.shown();assert.ok(!seen.has(shown),label+' changes the card');seen.add(shown);await same(t,f,{store,...options},label);};
 store.a.feeding[59]={...store.a.feeding[59],amount:'95 ml',timestamp:NOW-120000};f.push('feeding');await step('edited record',{});
 store.a.sleep=store.a.sleep.slice(1).concat({id:'s',startTime:NOW-9e5,endTime:NOW-6e5,duration:5,timestamp:NOW-6e5});f.push('sleep');await step('same number of records',{});
 const push=async(hass,label,extra={})=>{f.card.hass={...f.base,...hass,config:{...f.base.config,...hass.config},locale:{...f.base.locale,...hass.locale}};await step(label,{hass,...extra});};
 await push({config:{time_zone:'America/Los_Angeles'}},'time zone');
 await push({locale:{time_format:'12'}},'clock format');
 await push({language:'pl',locale:{language:'pl'}},'language');
 f.card.hass=f.base;await wait();
 f.clock.now=NOW+86400000;f.card.updateAllDisplays();await step('next day',{now:f.clock.now});
 f.clock.now=NOW;f.card._selectBaby(1);await wait();
 const other=f.shown();assert.ok(!seen.has(other));f.card._selectBaby(0);await wait();
 const reversed=await open(t,{store:{a:store.b,b:store.a}});assert.equal(other,reversed.shown(),'child');
 f.server.features.sleep.read=false;f.server.features.lactation.visible=false;f.push('access_policy');await wait();
 const history=f.card.shadowRoot.getElementById('historyType').innerHTML;
 assert.doesNotMatch(history,/sleep:|lactation:/);assert.match(history,/feeding:/);assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,/Entries: 240\./);
});

test('removing a permission in place hides the records from the remembered history',async t=>{
 const f=await open(t);const status=()=>f.card.shadowRoot.getElementById('historyStatus').textContent;assert.match(status(),/Entries: 240\./);
 f.card.babies[0].capabilities.features.diapers.read=false;f.card.updateHistoryDisplay();assert.match(status(),/Entries: 200\./);
});

test('a read replaced by a newer one is repeated, and a failed read is followed by a complete one',async t=>{
 const f=await open(t);f.reset();
 let release;f.server.gate=new Promise(resolve=>{release=resolve;});
 f.store.a.feeding.push({...record('feeding',0,1),id:'x1'});f.push('feeding');
 f.store.a.diapers.push({...record('diapers',0,1),id:'x2'});f.push('diapers');
 f.server.gate=null;release();await wait();
 assert.deepEqual(f.server.calls,['feeding','feeding','diapers']);
 assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,/Entries: 242\./);
 f.server.fail=true;f.push('sleep');await wait();assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,/unconfirmed/);
 f.server.fail=false;f.reset();f.card.shadowRoot.querySelector('[data-tab="history"]').click();await wait();
 assert.deepEqual([...f.server.calls].sort(),[...CATEGORIES].sort());assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,/Entries: 242\./);
 // An update notice without a known category reads everything, as before.
 f.reset();f.push('something_new');await wait();assert.equal(f.server.calls.length,6);
});

test('without a subscription a tab change still reads the records',async t=>{
 const f=await open(t);f.reset();f.card._backendUnsubEvents=null;
 f.card.shadowRoot.querySelector('[data-tab="sleep"]').click();await wait();assert.equal(f.server.calls.length,6);
});

test('stopping a timer adds the record to a new list',async t=>{
 const f=await open(t);const call=f.card.hass.callWS,before=f.card.sleepData.get('a');f.card._applyBackendTimers({sleep:{startTime:NOW-60000},bf:null});
 f.card.hass.callWS=async r=>r.type==='ha_baby_tracker/timer_stop'?{entry_id:'a',category:'sleep',entry:{id:'stopped',startTime:NOW-60000,endTime:NOW,duration:1,timestamp:NOW}}:call(r);
 assert.equal(await f.card.stopSleepTimer(),true);assert.equal(before.length,40);assert.equal(f.card.sleepData.get('a').at(-1).id,'stopped');
 assert.match(f.card.shadowRoot.getElementById('historyStatus').textContent,/Entries: 241\./);
});

test('the rhythm model gives the same result with a memo and drops it for new lists or another zone',()=>{
 const memo={},data=diary(500);data.feeding.push({date:'2026-10-25'},{timestamp:NOW+9e7},{type:'solid'});data.sleep.push({date:'2026-10-24',duration:'x'},{startTime:NOW,endTime:NOW-1},{date:'2026-10-25',duration:12});
 const check=args=>assert.deepEqual(buildBabyRhythmV53({...args,memo}),buildBabyRhythmV53(args));
 check({data,now:NOW,timeZone:'Europe/Warsaw'});const records=memo.records;
 check({data,now:NOW+86400000,timeZone:'Europe/Warsaw',offset:-1,weekStart:0});assert.equal(memo.records,records);
 check({data,now:NOW,timeZone:'America/Los_Angeles'});assert.notEqual(memo.records,records);
 check({data:{...data,feeding:data.feeding.slice(5)},now:NOW,timeZone:'America/Los_Angeles'});
 data.sleep.push({startTime:NOW-7200000,endTime:NOW-3600000});check({data,now:NOW,timeZone:'America/Los_Angeles'});
});

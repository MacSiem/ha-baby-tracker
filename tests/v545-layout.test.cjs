"use strict";
const {test}=require('node:test');const assert=require('node:assert/strict');const {open,wait}=require('./helpers/live-card.cjs');
const at=(day,clock)=>Date.parse(`2026-12-${day}T${clock}:00Z`),NOW=Date.parse('2026-12-23T10:00:00Z');
const lines=(f,id)=>[...f.card.shadowRoot.querySelectorAll(`#${id} .list-item-time`)].map(node=>node.textContent);
async function start(t,{lang='en',admin=false,store={},config={}}={}) {
 const f=await open(t,{cfg:[config],before:server=>{Object.assign(server.store,store);}});
 f.card.hass={...f.hass,language:lang,locale:{language:lang,time_format:'24',time_zone:'server'},user:{...f.hass.user,is_admin:admin}};await wait();return f;
}
const diaper=(id,day,clock)=>({id,type:'wet',time:clock,timestamp:at(day,clock)});

test('the recent lists show the day of every entry that is not from today',async t=>{
 const diapers=[diaper('1',23,'08:00'),diaper('2',22,'08:00'),diaper('3',21,'08:00'),diaper('4',24,'08:00')];
 for(const lang of ['en','pl']) {
  const f=await start(t,{lang,store:{diapers,feeding:diapers.map(x=>({...x,type:'bottle',amount:'120'}))}}),label=day=>f.card._historyDayLabelV53(day);
  const want=[`08:00 · ${label('2026-12-24')}`,'08:00',`08:00 · ${label('2026-12-22')}`,`08:00 · ${label('2026-12-21')}`];
  assert.deepEqual(lines(f,'diapersLis'),want);assert.deepEqual(lines(f,'feedingList'),want);assert.equal(new Set(want).size,4,'the same clock on four days reads differently');
 }
});

test('an open card names the day once midnight has passed',async t=>{
 const f=await start(t,{store:{diapers:[diaper('1',23,'08:00')],feeding:[{...diaper('2',23,'08:00'),type:'bottle',amount:'120'}],lactation:[{...diaper('3',23,'08:00'),type:'pump',side:'left',amount:50}]}});
 const lactation=()=>f.card.shadowRoot.getElementById('lactationList').textContent,wet=()=>f.card.shadowRoot.getElementById('wetCount').textContent;
 assert.deepEqual([lines(f,'diapersLis'),lines(f,'feedingList'),wet()],[['08:00'],['08:00'],'1']);
 let tick;f.w.clearInterval(f.card._minuteTickV54);f.card._minuteTickV54=null;const every=f.w.setInterval;f.w.setInterval=(fn,ms)=>{if(ms===60000)tick=fn;return every.call(f.w,()=>{},ms);};f.card._startMinuteTickV54();f.w.setInterval=every;
 const since=()=>f.card.shadowRoot.querySelector('.rhythm-kpis .stat-value').textContent;assert.equal(since(),'2 h 0 min');
 f.w.Date.now=()=>NOW+5*60000;tick();assert.equal(since(),'2 h 5 min');
 f.w.Date.now=()=>NOW+15*3600000;tick();
 assert.match(lines(f,'diapersLis')[0],/^08:00 · .*2026/);assert.match(lines(f,'feedingList')[0],/^08:00 · .*2026/);assert.match(lactation(),/08:00 · .*2026/);assert.equal(wet(),'0');
});

test('an entry without a clock keeps its words and its day',async t=>{
 const f=await start(t,{store:{diapers:[{id:'1',type:'wet',date:'2026-12-20'},{id:'2',type:'wet'}]}});
 assert.equal(lines(f,'diapersLis').length,2);for(const line of lines(f,'diapersLis'))assert.match(line,/^no time · \S/);
});

test('the amount of a bottle has its unit in the recent list, as in the full history',async t=>{
 const feed=(id,type,amount,clock)=>({id,type,amount,time:clock,timestamp:at(23,clock)});
 const store={feeding:[feed('1','bottle','120','09:00'),feed('2','bottle',90,'08:00'),feed('3','breast','15 min','07:00'),feed('4','bottle','120 ml','06:00'),feed('5','solid','2','05:00')]};
 const f=await start(t,{store});
 assert.deepEqual([...f.card.shadowRoot.querySelectorAll('#feedingList .list-item-subtitle')].map(x=>x.textContent),['120 ml','90 ml','15 min','120 ml','2']);
 for(const entry of store.feeding){const words=f.card._historyDetails({category:'feeding',type:entry.type,entry});assert.ok([].concat(words).join(' ').includes(String(entry.amount)+(typeof entry.amount==='number'||entry.amount==='120'?' ml':'')));}
 assert.equal(store.feeding[0].amount,'120','the saved entry is unchanged');
});

test('the comparison names both weeks, also for an earlier week',async t=>{
 const f=await start(t,{store:{feeding:[{id:'1',type:'bottle',amount:'1',time:'08:00',timestamp:at(22,'08:00')},{id:'2',type:'bottle',amount:'1',time:'08:00',timestamp:at(15,'08:00')},{id:'3',type:'bottle',amount:'1',time:'09:00',timestamp:at(15,'09:00')}]}});
 const said=lang=>{f.card._lang=lang;f.card.updateWeeklyStats(NOW);return [...f.card.shadowRoot.querySelectorAll('[data-rhythm-comparison] p:not(.summary-note)')].map(x=>x.textContent);};
 assert.deepEqual(said('en'),['Selected week: feedings 1 · sleep 0\u00a0h','Same period a week earlier: feedings 2 · sleep 0\u00a0h']);
 assert.deepEqual(said('pl'),['Wybrany tydzień: karmienia 1 · sen 0\u00a0h','Ten sam okres tydzień wcześniej: karmienia 2 · sen 0\u00a0h']);
 f.card._weeklyOffset=-1;assert.deepEqual(said('en'),['Selected week: feedings 2 · sleep 0\u00a0h','Same period a week earlier: feedings 0 · sleep 0\u00a0h']);
});

test('a file path breaks only after a slash',async t=>{
 for(const lang of ['pl','en']){const f=await start(t,{lang,config:{default_tab:'config'}}),path=[...f.card.shadowRoot.querySelectorAll('code')].find(x=>x.textContent==='/config/custom_sentences/{lang}/baby.yaml');
  assert.ok(path,lang);assert.equal(path.innerHTML,'/config/<wbr>custom_sentences/<wbr>{lang}/<wbr>baby.yaml');}
});

test('household access stays inside the card, above the support link, through redraws',async t=>{
 const f=await start(t,{admin:true,config:{default_tab:'config',show_support:true},store:{}}),root=f.card.shadowRoot;
 f.card.babies[f.card.selectedBaby].capabilities={...f.card.babies[f.card.selectedBaby].capabilities,can_manage:true};f.card._syncPolicyEditorV53();
 const access=root.querySelector('[data-feature-access-v53]');assert.ok(access);assert.ok(root.querySelector('ha-card.card').contains(access));
 access.open=true;let left=0;new f.w.MutationObserver(()=>{if(!access.isConnected)left++;}).observe(root,{childList:true,subtree:true});
 for(let i=0;i<3;i++){f.card._lastHtml='';f.card.renderCard();await wait();
  assert.equal(root.querySelectorAll('[data-feature-access-v53]').length,1);assert.equal(root.querySelector('[data-feature-access-v53]'),access,'the same editor, with its draft');assert.ok(root.querySelector('ha-card.card').contains(access));assert.equal(access.open,true);assert.equal(left,0);}
 const support=root.querySelector('.donate-section');assert.ok(support);assert.ok(access.compareDocumentPosition(support)&4,'the support link comes after it');assert.match(support.style.padding,/16px/);assert.deepEqual([...support.children].map(x=>x.tagName),['A','BUTTON'],'nothing the removed styles of the old support block could apply to');
});

test('Polish Settings call the integration by its name in Home Assistant',async t=>{
 const f=await start(t,{lang:'pl',config:{default_tab:'config'}}),text=f.card.shadowRoot.querySelector('ha-card').textContent;
 assert.doesNotMatch(text,/Baby and Lactation/);assert.match(text,/Integracja Baby Tracker rejestruje kartę automatycznie/);assert.match(text,/do obsługi tego dziennika przez asystenta głosowego \(Assist\)/);
});

test('the selected tab stands out in the dark theme and the dashboard controls do not look disabled',async t=>{
 const light=hex=>{const c=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(v=>v<=.03928?v/12.92:((v+.055)/1.055)**2.4);return .2126*c[0]+.7152*c[1]+.0722*c[2];};
 const ratio=(a,b)=>{const [x,y]=[light(a),light(b)].sort((p,q)=>q-p);return (x+.05)/(y+.05);};
 const f=await start(t,{admin:true,config:{default_tab:'config'}}),css=[...f.card.shadowRoot.querySelectorAll('style')].map(x=>x.textContent).join('\n');
 const frame=/:host\(\.bento-dark\) \.tabs \.tab-button\.active \{[^}]*inset 0 0 0 2px (#[0-9a-f]{6}) !important/.exec(css);assert.ok(frame);
 for(const dark of ['#1c1c1c','#111111','#16213e'])assert.ok(ratio(frame[1],dark)>=3,dark);
 const rule=/\[data-baby-dashboard-footer\] button\{[^}]*\}/.exec(css);assert.ok(rule);assert.match(rule[0],/background:var\(--card-background-color/);assert.doesNotMatch(rule[0],/secondary-background/);
});

test('without a new day the minute tick reads no record again, but time since feeding moves on',async t=>{
 const f=await start(t,{store:{diapers:[diaper('1',23,'08:00')],feeding:[{...diaper('2',23,'08:00'),type:'bottle',amount:'120'}]}}),card=f.card,Card=Object.getPrototypeOf(card);
 let tick;f.w.clearInterval(card._minuteTickV54);card._minuteTickV54=null;const every=f.w.setInterval;f.w.setInterval=(fn,ms)=>{if(ms===60000)tick=fn;return every.call(f.w,()=>{},ms);};card._startMinuteTickV54();f.w.setInterval=every;
 const since=()=>card.shadowRoot.querySelector('.rhythm-kpis .stat-value').textContent,calls={};
 for(const name of ['updateAllDisplays','_rhythmModelV53','updateHistoryDisplay','_recentEntriesV53']){calls[name]=0;const own=Card[name];card[name]=function(...args){calls[name]++;return own.apply(this,args);};}
 for(const minutes of [1,2,61]){f.w.Date.now=()=>NOW+minutes*60000;tick();assert.equal(since(),`${2+Math.floor(minutes/60)} h ${minutes%60} min`);}
 assert.deepEqual(calls,{updateAllDisplays:0,_rhythmModelV53:0,updateHistoryDisplay:0,_recentEntriesV53:0});
 // Undo of a newer feeding brings back the very text that was drawn first: it must not stay at what the tick wrote.
 f.w.Date.now=()=>NOW;card.updateWeeklyStats();assert.equal(since(),'2 h 0 min');
 f.w.Date.now=()=>NOW+14*3600000;tick();assert.equal(calls.updateAllDisplays,1,'a new day reads them once');tick();assert.equal(calls.updateAllDisplays,1);
});

test('day and clock of a recent entry are in the same time zone, the one of the profile',async t=>{
 const night=Date.parse('2026-12-22T23:30:00Z'),evening=Date.parse('2026-12-22T22:30:00Z'); // Warsaw 00:30 on 23 and 23:30 on 22; New York 18:30 and 17:30 on 22
 const row=(id,timestamp)=>({id,type:'wet',time:'',timestamp}),store={diapers:[row('1',night),row('2',evening)],feeding:[{...row('3',night),type:'bottle',amount:'1'}],lactation:[{...row('4',night),type:'pump',side:'left',amount:5}]};
 const f=await open(t,{before:server=>Object.assign(server.store,store)}),real=f.w.Intl.DateTimeFormat.prototype.resolvedOptions;
 const own=real.call(new f.w.Intl.DateTimeFormat()).timeZone;f.w.Intl.DateTimeFormat.prototype.resolvedOptions=function(){const o=real.call(this);return {...o,timeZone:o.timeZone===own?'Europe/Warsaw':o.timeZone};};
 t.after(()=>{f.w.Intl.DateTimeFormat.prototype.resolvedOptions=real;});
 f.card.hass={...f.hass,config:{...f.hass.config,time_zone:'America/New_York'},locale:{language:'en',time_format:'24',time_zone:'local'}};await wait();
 assert.equal(f.card._formatV53().timeZone,'Europe/Warsaw');assert.equal(f.card._historyZone(),'America/New_York');f.card.updateAllDisplays();
 const list=f.card.shadowRoot.getElementById('lactationList').textContent;
 assert.deepEqual(lines(f,'diapersLis'),['00:30','23:30 · '+f.card._historyDayLabelV53('2026-12-22')]);assert.deepEqual(lines(f,'feedingList'),['00:30']);assert.match(list,/00:30/);assert.doesNotMatch(list,/2026/);
 // now New York's evening of 22 December is yesterday in Warsaw as well
 f.w.Date.now=()=>Date.parse('2026-12-24T01:00:00Z');f.card.updateAllDisplays();assert.equal(lines(f,'diapersLis')[0],'00:30 · '+f.card._historyDayLabelV53('2026-12-23'));
});

test('milk typed with its unit does not get a second one',async t=>{
 const milk=(id,amount,clock)=>({id,type:'pump',side:'left',amount,time:clock,timestamp:at(23,clock)}),rows=[milk('1','80 ml','09:00'),milk('2','80','08:00'),milk('3',80,'07:00')];
 const f=await start(t,{store:{lactation:rows}}),list=f.card.shadowRoot.getElementById('lactationList').textContent;
 assert.doesNotMatch(list,/ml\s*ml/);assert.equal(list.match(/80 ml/g).length,3);
 for(const entry of rows){const words=[].concat(f.card._historyDetails({category:'lactation',type:'pump',entry})).join(' ');assert.match(words,/80 ml/);assert.doesNotMatch(words,/ml ml/);}
});

test('the changelog says where Close is',()=>{
 assert.match(require('node:fs').readFileSync('CHANGELOG.md','utf8'),/In the full card the message with Undo now has \*\*Close\*\*/);
});

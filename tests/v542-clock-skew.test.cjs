"use strict";
// 5.4.2: Home Assistant's clock may run ahead of the browser's (records saved
// with HA's time, such as timers, actions or automations). A record up to
// 300 s ahead of the browser's now is a record of now; further ahead it keeps
// the date hint in the weekly rhythm. 5.4.4: Tile and Compact ignore such a
// future record, like the sensors, and count from the latest past one.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const NOW=Date.parse('2026-10-20T10:00:00Z');

function fixture(t,{ahead,variant='tile',lang='en'}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;
 w.eval(source);w.Date.now=()=>NOW;
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-01-01',capabilities:{revision:0,can_manage:false,features}}];
 const hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:false,is_active:true},
  connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callWS:async r=>{throw Error('Unexpected '+r.type);}};
 const card=w.document.createElement('ha-baby-tracker');card._lang=lang;card._backendAvailable=true;card._backendChecked=true;card.babies=structuredClone(children);
 w.document.body.append(card);card.setConfig({show_help:false,show_support:false,child:'a',variant});card._hass=hass;
 card.feedingData.set('a',[{id:'past',type:'bottle',amount:'90',timestamp:NOW-7200000},{id:'new',type:'bottle',amount:'60',timestamp:NOW+ahead}]);
 card._lastSmallStructureV53=null;card.renderCard();
 t.after(()=>{card.remove();w.close();});
 return {w,card,root:card.shadowRoot};
}

for(const [ahead,skew] of [[6,true],[299000,true],[301000,false]]) {
 test(`tile "since feeding" with a record ${ahead} ms ahead of the browser clock`,t=>{
  const f=fixture(t,{ahead});f.card._updateSmallFactsV53();
  const text=f.root.querySelector('[data-baby-fact="feeding-short"]').textContent;
  assert.equal(text,skew?'0 min':'2 h 0 min');
  const last=f.root.querySelector('[data-baby-fact="feeding"]')?.textContent;
  if(last!==undefined)assert.match(last,skew?/60\sml/:/90\sml/);
 });
 test(`weekly rhythm "since feeding" with a record ${ahead} ms ahead (pl)`,t=>{
  const f=fixture(t,{ahead,variant:'full',lang:'pl'});let container=f.root.getElementById('weeklyStats');if(!container){container=f.w.document.createElement('div');container.id='weeklyStats';f.root.append(container);}
  f.card.updateWeeklyStats(NOW);
  assert.match(container.textContent,skew?/Od karmienia\s*0 h 0 min/:/Od karmienia\s*2 h 0 min/);
  assert.equal(/Sprawdź przyszłą datę karmienia/.test(container.textContent),!skew);
 });
}

test('compact "last feeding" skips a record from a phone clock an hour ahead (5.4.4)',t=>{
 const f=fixture(t,{ahead:3600000,variant:'compact'});f.card._updateSmallFactsV53();
 const last=f.root.querySelector('[data-baby-fact="feeding"]');
 assert.ok(last,'compact card shows the last feeding');
 assert.match(last.textContent,/90\sml/);
 assert.doesNotMatch(last.textContent,/60\sml/);
});

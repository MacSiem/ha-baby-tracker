"use strict";
// Compact and Tile without a connection: the fact behind "Feeding:", "Diaper:" or "Sleep:" says the
// same words in Polish, whatever the gender of the label.
const {test}=require('node:test');const assert=require('node:assert/strict');
const {open,wait}=require('./helpers/live-card.cjs');

const facts={compact:['feeding','diapers','sleep'],tile:['feeding','feeding-short']};
for(const variant of ['compact','tile'])for(const [lang,text,read] of [['pl','Nie potwierdzono','Odczyt niepotwierdzony'],['en','Unconfirmed','Read unconfirmed']]){
 test(`${variant} ${lang}: the facts of a card without a connection`,async t=>{
  const f=await open(t,{cfg:[{variant}]}),{card}=f,q=key=>card.shadowRoot.querySelector(`[data-baby-fact="${key}"]`);
  if(lang!=='en'){card.hass={...f.hass,language:lang,locale:{language:lang,time_format:'24'}};await wait();}
  for(const key of facts[variant])assert.notEqual(q(key).textContent,text,key+' while connected');
  f.drop();await wait();
  for(const key of facts[variant])assert.equal(q(key).textContent,text,key);
  if(variant==='compact')assert.equal(q('today').textContent,read);
  // The longer words under the pointer name what was not confirmed.
  assert.match(q('feeding').title,lang==='pl'?/^Odczyt niepotwierdzony — nie udało się/:/^Unconfirmed — saved records/);
 });
}

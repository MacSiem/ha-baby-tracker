"use strict";
// What Undo did not remove stays on the full card until Close, as long as it takes to read.
const {test}=require('node:test');const assert=require('node:assert/strict');
const {open,wait}=require('./helpers/live-card.cjs');

async function undo(t,change) {
 const f=await open(t),{card,server}=f,q=sel=>card.shadowRoot.querySelector(sel),rows=server.store;
 server.write=r=>{
  if(r.type.endsWith('delete_entry')){const list=rows[r.category],i=list.findIndex(x=>x.id===r.record_id);if(i>=0)list.splice(i,1);return {deleted:i>=0};}
  return {entry_id:r.entry_id,entries:r.entries.map(({category,entry})=>{rows[category].push({...entry});return {category,entry:{...entry}};})};};
 await f.tab('feeding');q('#feedingType').value='breast';q('#feedingAmount').value='15 min';q('#addFeedingBtn').click();await wait();
 // The card learns from the server that somebody else changed the entry.
 change(rows);for(const category of ['feeding','lactation'])for(const tell of [...server.live])tell({data:{entry_id:'a',category}});await wait();
 q('[data-baby-undo-v544] button').click();await wait();
 return {f,card,message:()=>q('[data-baby-bar]'),redraw:async()=>{card._lastHtml='';card.renderCard();await wait();}};
}
const edit=list=>{list[0]={...list[0],notes:'changed'};};

for(const [name,text,change] of [
 // One half of the pair was deleted elsewhere, the other one changed.
 ['only part removed',/Only part of the entry is removed\./,rows=>{rows.lactation.length=0;edit(rows.feeding);}],
 ['nothing removed',/Not undone: the entry was changed/,rows=>{edit(rows.feeding);edit(rows.lactation);}],
])test(`${name}: the message stays until Close and does not come back`,async t=>{
 const s=await undo(t,change),{f}=s;assert.match(s.message().textContent,text);
 await f.advance(60000);assert.match(s.message()?.textContent||'',text,'still there after a minute');
 await s.redraw();assert.match(s.message()?.textContent||'',text,'and after a redraw');
 s.message().querySelector('button').click();await wait();assert.equal(s.message(),null);
 await s.redraw();assert.equal(s.message(),null,'closed for good');
});

test('an entry that is removed says so for 3.5 seconds',async t=>{
 const s=await undo(t,()=>{}),{f}=s;assert.match(s.message().textContent,/Entry undone\./);
 await f.advance(3600);assert.equal(s.message(),null);await s.redraw();assert.equal(s.message(),null);
});

test('the next save takes the message away, also after a redraw',async t=>{
 const s=await undo(t,rows=>{edit(rows.feeding);edit(rows.lactation);}),{f,card}=s,q=sel=>card.shadowRoot.querySelector(sel);
 await f.advance(5000);q('#feedingType').value='bottle';q('#feedingAmount').value='120';q('#addFeedingBtn').click();await wait();
 assert.match(s.message().textContent,/Entry saved\./);await s.redraw();assert.doesNotMatch(card.shadowRoot.textContent,/Not undone/);
});

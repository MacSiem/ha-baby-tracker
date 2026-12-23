"use strict";
// 5.4.5: an open card after a Home Assistant restart, an integration reload and
// a change of children or of the user's own permissions.
const {test}=require('node:test');const assert=require('node:assert/strict');const {open,wait,unknown}=require('./helpers/live-card.cjs');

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
 for(let i=0;i<3;i++){f.drop();await wait();f.take();f.reconnect();await wait();assert.deepEqual(f.take(),{subscribe:3,get_data:18,list_children:3});assert.equal(f.server.live.size,3);}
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
 f.card._loadBackendData();await wait();assert.match(f.status(),/unconfirmed/);assert.deepEqual(f.take(),{get_data:6,list_children:1});assert.equal(f.records(),0);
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
 assert.deepEqual(f.take(),{list_children:1,get_data:5});assert.match(f.status(),/Entries: 0\./);assert.equal(f.server.live.size,1);
 await f.show(false);await f.advance(300000);await f.show(true);assert.deepEqual(f.take(),{list_children:1},'nothing changed');
 // The same after the view with the card was left for longer.
 f.card.remove();f.server.features.diapers={visible:true,read:true,execute:true};await f.advance(300000);f.w.document.body.append(f.card);await wait();
 assert.match(f.status(),/Entries: 1\./);assert.equal(f.server.live.size,1);
});

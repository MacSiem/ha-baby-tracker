"use strict";
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
const wait=async()=>{for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));};
async function open(t,lang,backend=true) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);w.console.debug=()=>{};
 const card=w.document.createElement('ha-baby-tracker');w.document.body.append(card);card.setConfig({default_tab:'config'});
 card.hass={states:{},themes:{},config:{time_zone:'UTC',components:[]},language:lang,locale:{language:lang},user:{id:'admin',is_admin:true,is_active:true},connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),callService:async()=>{},callWS:async r=>{
  if(r.type==='get_config')return {state:'RUNNING',components:backend?['ha_baby_tracker']:[]};if(!backend)throw {code:'unknown_command'};
  if(r.type==='ha_baby_tracker/list_children')return {children:[{entry_id:'a',name:'Ala'}]};
  if(r.type==='ha_baby_tracker/get_data')return {entry_id:'a',category:r.category,data:[],running_timers:{sleep:null,bf:null}};throw {code:'unknown_command'};}};
 await wait();t.after(()=>{card.remove();w.close();});return card.shadowRoot;
}
for(const [lang,label,dismiss] of [['pl','Opcjonalne wsparcie dla HA Tools','Ukryj link wsparcia'],['en','Optional support for HA Tools','Dismiss support link']])
 test(`the support link is in the card language (${lang})`,async t=>{
  const root=await open(t,lang);assert.equal(root.querySelector('.donate-section a').textContent,label);assert.equal(root.querySelector('.support-dismiss').getAttribute('aria-label'),dismiss);
 });
for(const backend of [true,false]) test(`Polish Settings and help use Home Assistant names and plain Polish (${backend?'integration':'card only'})`,async t=>{
 const root=await open(t,'pl',backend),copy=root.querySelector('ha-card').cloneNode(true);copy.querySelectorAll('style,pre,code').forEach(node=>node.remove());
 const text=copy.textContent;
 assert.doesNotMatch(text,/sentences|Developer Tools|fallback|browser-scoped|Lovelace|storage|dashboard/i);
 assert.match(text,/Ustawienia → Narzędzia → Asystent \(w starszych wersjach: Narzędzia deweloperskie → Assist\)/);assert.match(text,/Język komend:/);
 assert.match(text,backend?/Bez integracji karta zapisuje dane tylko w tej przeglądarce\./:/lokalnie w przeglądarce/);
});
test('English voice steps name the current and the older Home Assistant page',async t=>{
 assert.match((await open(t,'en')).textContent,/Test in Settings → Tools → Assist \(in older versions: Developer tools → Assist\)/);
});
test('no Polish text of the card says dashboard',()=>{
 const text=source.replace(/\\u([0-9a-f]{4})/gi,(_,code)=>String.fromCharCode(parseInt(code,16)));
 const polish=[...text.matchAll(/'(?:[^'\\\n]|\\.)*'/g)].map(match=>match[0]).filter(value=>/dashboard/i.test(value)&&(/[ąćęłńóśźż]/i.test(value)||/dashboard(u|y|ów|em|zie)\b/i.test(value)||/Dodaj/.test(value)));
 assert.deepEqual(polish,[]);
});

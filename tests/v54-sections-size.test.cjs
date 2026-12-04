"use strict";
// Guards the Sections (grid) size contract. Home Assistant gives a card a
// fixed-height box only when getGridOptions() (merged with the dashboard's
// grid_options) yields a numeric `rows`: height = rows * 56 px + (rows - 1)
// * 8 px. Content taller than that box is drawn over the next card. Compact
// is 334 px tall at a 320 px phone (6 columns) and 262 px at 390 px, so it
// must not declare a fixed four-row (248 px) box; Home Assistant then sizes
// it to its content ("auto"). Measured in a real HA 2026.11.3 Sections view
// outside the repo (Docker + headless Chrome).
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
// Same rules as computeCardGridSize() in the HA frontend (2025.2 to 2026.11).
const clamp=(v,min,max)=>Math.min(max??Infinity,Math.max(min??-Infinity,v));
function sectionsBox(element,config={}){
 const o={...element,...(config.grid_options||{})};const rows=o.rows??'auto';
 const r=typeof rows==='string'?rows:clamp(rows,o.min_rows,o.max_rows);
 return {rows:r,fixedHeight:typeof r==='number'?r*56+(r-1)*8:null};
}
function card(t,variant,lang='pl'){
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const c=w.document.createElement('ha-baby-tracker');c._lang=lang;c._backendAvailable=true;c._backendChecked=true;c.babies=[{entry_id:'a',name:'Ola',capabilities:{revision:0,can_manage:false,features}}];
 w.document.body.append(c);c.setConfig({show_help:false,show_support:false,child:'a',variant});
 c._hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'24'},language:lang,user:{id:'parent',is_admin:false,is_active:true},connection:{connected:true}};c._lastSmallStructureV53=null;c.renderCard();
 t.after(()=>{c.remove();w.close();});return c;
}

test('Compact gets its content height in Sections, never a fixed box it can outgrow',t=>{
 for(const lang of ['pl','en']){
  const c=card(t,'compact',lang),o=c.getGridOptions();
  assert.equal(c.shadowRoot.querySelectorAll('[data-baby-quick]').length,3,'quick actions stay');
  assert.equal(o.columns,6);assert.equal(o.min_columns,6);
  assert.ok(o.rows===undefined||o.rows==='auto',`Compact must not declare fixed rows (got ${o.rows})`);
  assert.deepEqual(sectionsBox(o),{rows:'auto',fixedHeight:null});
  // A height picked in the layout editor is kept, but never below the 4 rows
  // (248 px) that the wide Compact (222 px) needs.
  assert.equal(o.min_rows,4);
  assert.deepEqual(sectionsBox(o,{grid_options:{rows:3}}),{rows:4,fixedHeight:248});
  assert.deepEqual(sectionsBox(o,{grid_options:{rows:6}}),{rows:6,fixedHeight:376});
  assert.equal(c.getCardSize(),4,'masonry size unchanged');
 }
});

test('Tile keeps one fixed 56 px row and its content is built to fit it',t=>{
 const c=card(t,'tile'),o=c.getGridOptions();
 assert.deepEqual(sectionsBox(o),{rows:1,fixedHeight:56});
 const css=c.shadowRoot.querySelector('style').textContent;
 assert.match(css,/ha-card\[data-baby-variant="tile"\]\{display:flex;align-items:center;gap:8px;padding:5px;min-height:56px\}/);
 assert.match(css,/ha-card\{box-sizing:border-box;/);
 assert.match(css,/button\{box-sizing:border-box;min-width:44px;min-height:44px;/,'44 px controls + 2 x 5 px padding + border = 56 px');
 assert.equal(c.getCardSize(),1);
});

test('Full diary stays content-sized',t=>{
 const c=card(t,'full'),o=c.getGridOptions();
 assert.equal(o.rows,undefined);assert.deepEqual(sectionsBox(o),{rows:'auto',fixedHeight:null});
});

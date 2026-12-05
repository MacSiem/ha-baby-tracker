"use strict";
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const {JSDOM}=require('jsdom');
const source=fs.readFileSync('custom_components/ha_baby_tracker/www/ha-baby-tracker.js','utf8');
// Container-query layout itself needs a browser; this guards the CSS contract
// (no ellipsis on compact rows, label above value below 360 px). A headless
// Chromium measurement at 300-390 px is kept outside the repo as evidence.
function fixture(t,config={},{lang='en'}={}) {
 const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window;w.HTMLCanvasElement.prototype.getContext=()=>null;w.eval(source);
 const features=Object.fromEntries(['feeding','lactation','diapers','sleep','growth','history','export','panel'].map(k=>[k,{visible:true,read:true,execute:true}]));
 const card=w.document.createElement('ha-baby-tracker');card._lang=lang;card._backendAvailable=true;card._backendChecked=true;card.babies=[{entry_id:'a',name:'Aleksandra Konstantynopolitańczykiewiczówna',capabilities:{revision:0,can_manage:false,features}}];
 w.document.body.append(card);card.setConfig({show_help:false,show_support:false,child:'a',variant:'compact',...config});
 card._hass={states:{},themes:{},config:{time_zone:'UTC'},locale:{language:lang,time_format:'12'},language:lang,user:{id:'parent',is_admin:false,is_active:true},connection:{connected:true}};card._lastSmallStructureV53=null;card.renderCard();
 t.after(()=>{card.remove();w.close();});return {w,card,root:card.shadowRoot};
}

test('compact fact rows wrap instead of ending in an ellipsis and stay one label+value row',t=>{
 const f=fixture(t,{},{lang:'pl'});const css=f.root.querySelector('style').textContent;
 const rules=css.replace(/@container[^{]*\{((?:[^{}]*\{[^}]*\})*)\}/g,'').split('}');
 for(const rule of rules){const [selector,body='']=rule.split('{');if(/baby-small-facts|baby-fact/.test(selector))assert.doesNotMatch(body,/text-overflow:ellipsis|white-space:nowrap|overflow:hidden/,selector);}
 assert.match(css,/\.baby-small-facts>span\{min-width:0;white-space:normal;overflow-wrap:break-word\}/);
 assert.doesNotMatch(css,/\.baby-fact\{display:grid/,'label stays on the value row so Compact keeps its four-row height');
 for(const key of ['feeding','diapers','sleep']){const value=f.root.querySelector(`[data-baby-fact="${key}"]`);assert.equal(value.previousElementSibling?.className,'baby-fact-label');assert.equal(value.parentElement.className,'baby-fact');}
 f.card.feedingData.set('a',[{id:'x',timestamp:Date.now()-60000,type:'breast',amount:''}]);f.card._updateSmallFactsV53();
 const value=f.root.querySelector('[data-baby-fact="feeding"]').textContent;assert.ok(!value.includes('…'));assert.match(value,/Karmienie piersią/);
 // The one-line child name keeps its full text available.
 const title=f.root.querySelector('header strong');assert.equal(title.getAttribute('title'),'Aleksandra Konstantynopolitańczykiewiczówna');assert.match(f.root.querySelector('[data-baby-open]').getAttribute('aria-label'),/Aleksandra Konstantynopolitańczykiewiczówna/);
});

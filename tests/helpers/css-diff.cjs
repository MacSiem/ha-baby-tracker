"use strict";
// 5.4.4 (V8): runtime proof for removed CSS. The stylesheet text is taken from
// what the card really renders, the old card is rendered in jsdom in many
// states, and every removed selector is matched against the live DOM of every
// state (shadow roots included). Nothing is parsed from markup strings, so a
// <style> element cannot swallow the document. Invalid selectors throw.
const {execFileSync}=require('node:child_process');
const {JSDOM,VirtualConsole}=require('jsdom');

const CARD='custom_components/ha_baby_tracker/www/ha-baby-tracker.js';

function sourceAt(ref) {
  try { return execFileSync('git',['show',`${ref}:${CARD}`],{encoding:'utf8',maxBuffer:64<<20,stdio:['ignore','pipe','ignore']}); }
  catch (_) { return null; }
}

// Splits on top-level commas: commas inside (), [] or quotes stay.
function splitSelectorList(text) {
  const parts=[];let depth=0,quote=null,current='';
  for (let i=0;i<text.length;i++) {
    const ch=text[i];
    if (quote) { current+=ch; if (ch==='\\') { current+=text[++i]??''; } else if (ch===quote) quote=null; continue; }
    if (ch==='"'||ch==="'") { quote=ch; current+=ch; continue; }
    if (ch==='('||ch==='[') depth++;
    if (ch===')'||ch===']') depth--;
    if (depth<0) throw new Error(`Unbalanced selector: ${text}`);
    if (ch===','&&depth===0) { parts.push(current.trim()); current=''; } else current+=ch;
  }
  if (depth!==0||quote) throw new Error(`Unbalanced selector: ${text}`);
  parts.push(current.trim());
  return parts.filter(Boolean);
}

// Index of the brace closing the block that opens at `open`, skipping strings.
function closingBrace(css,open) {
  let depth=0,quote=null;
  for (let i=open;i<css.length;i++) {
    const ch=css[i];
    if (quote) { if (ch==='\\') i++; else if (ch===quote) quote=null; continue; }
    if (ch==='"'||ch==="'") { quote=ch; continue; }
    if (ch==='{') depth++;
    if (ch==='}'&&--depth===0) return i;
  }
  throw new Error('Unbalanced CSS block');
}

const GROUPING=/^@(media|supports|container|layer|document)\b/i;

// Returns style rules (with their @media/@container context) and @keyframes names.
function parseCss(css,context='',out={rules:[],keyframes:[]}) {
  css=css.replace(/\/\*[\s\S]*?\*\//g,'');
  let i=0;
  while (i<css.length) {
    const open=css.indexOf('{',i);
    if (open<0) { if (css.slice(i).replace(/;/g,'').trim()) throw new Error(`Trailing CSS: ${css.slice(i,i+80)}`); break; }
    let prelude=css.slice(i,open);
    // Drop statements such as @import ...; before the block.
    prelude=prelude.slice(prelude.lastIndexOf(';')+1).trim();
    const close=closingBrace(css,open),body=css.slice(open+1,close);
    if (GROUPING.test(prelude)) parseCss(body,`${context}${prelude.replace(/\s+/g,' ')} `,out);
    else if (/^@(-[a-z]+-)?keyframes\b/i.test(prelude)) out.keyframes.push(prelude.split(/\s+/)[1]);
    else if (prelude.startsWith('@')) { /* @font-face, @property: no selector */ }
    else if (prelude) for (const part of splitSelectorList(prelude)) out.rules.push({context:context.trim(),selector:part,body:body.replace(/\s+/g,' ').trim()});
    i=close+1;
  }
  return out;
}

const key=rule=>`${rule.context}|${rule.selector}`;

// Rules present in the old stylesheets and missing from the new ones; also any
// rule whose declarations changed, and @keyframes that disappeared.
function diffCss(oldCss,newCss) {
  const before=parseCss(oldCss),after=parseCss(newCss);
  const kept=new Map(after.rules.map(rule=>[key(rule),rule.body]));
  const oldKeys=new Map(before.rules.map(rule=>[key(rule),rule.body]));
  const removed=[...new Map(before.rules.filter(rule=>!kept.has(key(rule))).map(rule=>[key(rule),rule])).values()];
  const changed=after.rules.filter(rule=>oldKeys.has(key(rule))&&oldKeys.get(key(rule))!==rule.body&&!before.rules.some(old=>key(old)===key(rule)&&old.body===rule.body));
  const keyframes=[...new Set(before.keyframes)].filter(name=>!after.keyframes.includes(name));
  return {removed,changed,keyframes,oldRules:before.rules,newRules:after.rules};
}

// Removes pseudo-classes and pseudo-elements (except :is/:where/:has, whose
// arguments are reduced the same way) outside brackets and strings. The result
// is broader than the original: it matches whenever the original could match
// in some interaction state. :host(...) conditions are returned separately.
function reduceSelector(selector) {
  let out='',host=[],i=0;
  while (i<selector.length) {
    const ch=selector[i];
    if (ch==='['||ch==='"'||ch==="'") {
      const end=ch==='['?selector.indexOf(']',i):selector.indexOf(ch,i+1);
      if (end<0) throw new Error(`Unbalanced selector: ${selector}`);
      out+=selector.slice(i,end+1);i=end+1;continue;
    }
    if (ch!==':') { out+=ch;i++;continue; }
    const m=/^::?([-\w]+)/.exec(selector.slice(i));
    if (!m) throw new Error(`Invalid pseudo in selector: ${selector}`);
    let j=i+m[0].length,arg=null;
    if (selector[j]==='(') {
      let depth=0,k=j;
      for (;k<selector.length;k++) { if (selector[k]==='(') depth++; if (selector[k]===')'&&--depth===0) break; }
      if (k>=selector.length) throw new Error(`Unbalanced selector: ${selector}`);
      arg=selector.slice(j+1,k);j=k+1;
    }
    const name=m[1].toLowerCase();
    if (name==='host'||name==='host-context') { if (arg) host.push(arg); out+=' ';}
    else if (!m[0].startsWith('::')&&['is','where','has'].includes(name)&&arg!==null) {
      const inner=splitSelectorList(arg).map(part=>reduceSelector(part).plain||'*');
      out+=`:${name}(${inner.join(', ')})`;
    }
    i=j;
  }
  // Fill compounds emptied by the reduction.
  const tokens=out.replace(/\s*([>+~])\s*/g,' $1 ').trim().split(/\s+/).filter(Boolean);
  const filled=[];
  for (const token of tokens) {
    const comb=/^[>+~]$/.test(token);
    if (comb&&(!filled.length||/^[>+~]$/.test(filled.at(-1)))) filled.push('*');
    filled.push(token);
  }
  if (filled.length&&/^[>+~]$/.test(filled.at(-1))) filled.push('*');
  return {plain:filled.join(' '),host};
}

function shadowRoots(doc) {
  const roots=[],walk=node=>{for (const el of node.querySelectorAll('*')) if (el.shadowRoot) { roots.push(el.shadowRoot);walk(el.shadowRoot); }};
  walk(doc);return roots;
}

// True when the selector (reduced) matches an element in any snapshot of a
// rendered shadow root. An invalid selector throws; it is never treated as unused.
function selectorUsed(snapshots,selector) {
  const {plain,host}=reduceSelector(selector);
  for (const {host:hostEl,root} of snapshots) {
    if (!host.every(cond=>{const reduced=reduceSelector(cond).plain;return !reduced||hostEl.matches(reduced);})) continue;
    if (!plain||root.querySelectorAll(plain).length>0) return true;
  }
  return false;
}

// Copies every shadow root of the document (host classes and attributes kept)
// so later states can be compared after the window is closed.
function snapshot(doc) {
  return shadowRoots(doc).map(root=>{
    const host=root.host.cloneNode(false),frag=doc.createDocumentFragment();
    for (const node of root.childNodes) frag.append(node.cloneNode(true));
    const css=[...root.querySelectorAll('style')].map(style=>style.textContent);
    return {host,root:frag,css,elements:frag.querySelectorAll('*').length};
  });
}

const TABS=['feeding','lactation','diapers','sleep','growth','history','config'];
const CATEGORIES=['feeding','lactation','diapers','sleep','growth','history','export','panel'];
const NOW=Date.parse('2026-12-16T10:00:00Z');
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r));};

function diary(kind) {
  if (kind==='empty') return {};
  const rows=n=>Array.from({length:n},(_,i)=>i);
  const at=i=>NOW-(i+1)*3*3600000,day=i=>new Date(at(i)).toISOString().slice(0,10);
  return {
    feeding:rows(24).map(i=>({id:`f${i}`,type:['bottle','breast','solid'][i%3],amount:i%3===1?'12 min':String(60+i),side:i%2?'left':'right',notes:i%4?'':'note',timestamp:at(i),date:day(i)})),
    lactation:rows(18).map(i=>({id:`l${i}`,ts:at(i),amount:40+i,side:i%2?'left':'right',date:day(i)})),
    diapers:rows(24).map(i=>({id:`d${i}`,type:['wet','dirty','both'][i%3],timestamp:at(i),date:day(i),notes:i%5?'':'rash'})),
    sleep:rows(18).map(i=>({id:`s${i}`,startTime:at(i)-5400000,endTime:at(i),duration:90,date:day(i)})),
    growth:rows(9).flatMap(i=>[{id:`gw${i}`,type:'weight',value:4+i/4,date:day(i*20)},{id:`gh${i}`,type:'height',value:55+i,date:day(i*20)},{id:`gc${i}`,type:'headCirc',value:36+i/3,date:day(i*20)}]),
  };
}

// Renders `source` in jsdom in every state and passes a snapshot of each.
// mode: integration | card-only; role: admin | household | readonly (household
// member who may read but not log diapers and sleep); variant: full | tile |
// compact (the card has no other variant; an unknown one renders Full); data: empty | populated | sleeping; theme: light | dark.
// Language and theme alternate (en/light, pl/dark) so both appear in every
// combination of the other dimensions without doubling the run time.
async function renderStates(source,onState,{only=null}={}) {
  const errors=[];let states=0;
  for (const mode of ['integration','card-only'])
  for (const role of mode==='integration'?['admin','household','readonly']:['admin','household'])
  for (const variant of ['full','tile','compact'])
  for (const data of ['empty','populated','sleeping']) {
    const [lang,theme]=(states++)%2?['pl','dark']:['en','light'];
    if (only&&!only({mode,role,variant,data})) continue;
    const label=`${mode}/${role}/${variant}/${data}/${theme}/${lang}`;
    const dom=new JSDOM('',{url:'http://localhost/',runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:new VirtualConsole()}),w=dom.window;
    w.HTMLCanvasElement.prototype.getContext=()=>null;const dialog=w.HTMLDialogElement.prototype;dialog.showModal||=function(){this.setAttribute('open','');};dialog.show||=dialog.showModal;dialog.close||=function(){this.removeAttribute('open');};
    w.addEventListener('error',event=>errors.push(`${label}: ${event.message}`));
    try {
      w.eval(source);w.Date.now=()=>NOW;
      const features=Object.fromEntries(CATEGORIES.map(k=>[k,{visible:true,read:true,execute:!(role==='readonly'&&(k==='diapers'||k==='sleep'))}]));
      const children=[{entry_id:'a',name:'Alex',date_of_birth:'2025-06-01',capabilities:{revision:0,can_manage:role==='admin',features}},{entry_id:'b',name:'Ola',date_of_birth:'2026-09-01',capabilities:{revision:0,can_manage:role==='admin',features}}];
      let seq=0;
      const hass={states:{},themes:{darkMode:theme==='dark'},config:{time_zone:'Europe/Warsaw'},locale:{language:lang,time_format:'24'},language:lang,
        user:{id:'parent',is_admin:role==='admin',is_active:true},
        connection:Object.assign(new w.EventTarget(),{connected:true,subscribeMessage:async()=>()=>{}}),
        callWS:async r=>{
          if (r.type==='ha_baby_tracker/add_entries') return {entry_id:r.entry_id,entries:r.entries.map(item=>({category:item.category,entry:{...item.entry,id:'n'+(++seq)}}))};
          if (r.type==='ha_baby_tracker/delete_entry') return {entry_id:r.entry_id,deleted:true};
          return {};
        }};
      const card=w.document.createElement('ha-baby-tracker');card._lang=lang;
      if (mode==='integration') { card._backendAvailable=true;card._backendChecked=true;card.babies=structuredClone(children); }
      else { card._backendAvailable=false;card._backendChecked=true;card.babies=[{name:'Alex',birthDate:'2025-06-01'},{name:'Ola'}]; }
      w.document.body.append(card);
      card.setConfig({show_help:false,show_support:false,...(mode==='integration'?{child:'a'}:{}),variant});card._hass=hass;
      const baby=mode==='integration'?'a':card.getCurrentBaby?.()??0;
      const records=diary(data==='empty'?'empty':'populated');
      for (const [category,list] of Object.entries(records)) card[`${category}Data`]?.set(baby,structuredClone(list));
      if (data==='sleeping') card._applyBackendTimers({sleep:{startTime:NOW-2700000},bf:{startTime:NOW-600000,side:'left'}});
      card._applyThemeV54?.(hass);
      const take=async name=>{await tick();onState(snapshot(w.document),`${label}/${name}`);};
      if (variant==='full') {
        for (const tab of TABS) { card.selectedTab=tab;card._lastHtml='';card.renderCard();await take(tab); }
        if (mode==='integration'&&role!=='readonly') {
          card.selectedTab='diapers';card._lastHtml='';card.renderCard();
          const time=card.shadowRoot.getElementById('diapersTime');if (time) time.value='09:00';
          await card.addDiapers?.();await take('undo');
        }
      } else {
        card._lastSmallStructureV53=null;card.renderCard();card._updateSmallFactsV53?.();await take('small');
        for (const button of [...card.shadowRoot.querySelectorAll('[data-baby-quick]')]) {
          if (button.disabled) continue;
          button.click();await take(`quick-${button.dataset.babyQuick}`);
          const choice=card.shadowRoot.querySelector('.baby-quick-panel button:not([data-baby-quick])');
          if (choice) { choice.click();await take(`toast-${button.dataset.babyQuick}`); }
        }
        if (card._showQuickToastV54) { card._showQuickToastV54(lang==='pl'?'Zapisano':'Saved',()=>{});await take('toast-undo'); }
        const open=card.shadowRoot.querySelector('[data-baby-open]');
        if (open) { open.click();await take('diary'); }
      }
      card._applyBackendTimers?.({sleep:null,bf:null});card.remove();
    } catch (error) { errors.push(`${label}: ${error.stack||error}`); }
    finally { await tick();w.close(); }
  }
  return {errors};
}

module.exports={TABS,renderStates,CARD,sourceAt,splitSelectorList,parseCss,diffCss,reduceSelector,selectorUsed,shadowRoots,snapshot,JSDOM};

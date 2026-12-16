"use strict";
// 5.4.4 (V8): runtime proof that the CSS removed in commit c102b99 (dead
// rules) styles nothing. The card is rendered in jsdom in every state
// (integration and card-only; administrator, household member and read-only
// member; Full, Tile and Compact; every tab; empty and populated diary;
// sleeping with running timers; quick panels, quick toast with Undo, the
// saved-form Undo bar, locked controls, the diary dialog; light/en and
// dark/pl) and every removed selector is matched against the live DOM of each
// state. Pseudo-classes are dropped, so the check is broader than the browser.
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');
const H=require('./helpers/css-diff.cjs');
const FIXTURE=require('./fixtures/v544-removed-css.json');
const BEFORE='c102b99^',AFTER='c102b99';
const head=fs.readFileSync(H.CARD,'utf8');
const subset=({role,data})=>role==='admin'&&data==='populated';
const keyOf=rule=>`${rule.context}|${rule.selector}`;

async function collect(source,only) {
  const snaps=[],css=new Set(),subsetCss=new Set();
  const {errors}=await H.renderStates(source,(states,label)=>{
    const [mode,role,,data]=label.split('/');
    for (const state of states) { snaps.push(state);for (const text of state.css) { css.add(text);if (subset({mode,role,data})) subsetCss.add(text); } }
  },{only});
  assert.deepEqual(errors,[],'every state renders');
  assert.ok(snaps.length>(only?40:300),`states rendered: ${snaps.length}`);
  return {snaps,css:[...css].join('\n'),subsetCss:[...subsetCss].join('\n')};
}

const unusedIn=(snaps,rules)=>rules.filter(rule=>H.selectorUsed(snaps,rule.selector)).map(keyOf);
let headRender=null;
const renderHead=()=>headRender??=collect(head);

const before=H.sourceAt(BEFORE),after=H.sourceAt(AFTER);
test('selectors removed in c102b99 match no element of the old card in any state',{skip:before&&after?false:'needs the git history of c102b99 (checkout with fetch-depth: 0)',timeout:600000},async()=>{
  const old=await collect(before);
  const cut=await collect(after,subset);
  // The stylesheet text is the same in every state, so the subset gives the
  // complete stylesheet of the new card.
  assert.equal(old.subsetCss,old.css,'the admin/populated subset renders every stylesheet');
  const diff=H.diffCss(old.css,cut.css);
  assert.deepEqual(diff.changed,[],'no kept rule changed');
  assert.deepEqual(diff.removed.map(rule=>({context:rule.context,selector:rule.selector})),FIXTURE.removed,'removed selectors equal the fixture');
  assert.ok(diff.removed.length>=250,`removed selectors: ${diff.removed.length}`);
  assert.deepEqual(unusedIn(old.snaps,diff.removed),[],'no removed selector matches the old card');
  // Not vacuous: kept selectors do match.
  const used=diff.newRules.filter(rule=>H.selectorUsed(old.snaps,rule.selector)).length;
  assert.ok(used>=300,`kept selectors matching the old card: ${used}`);
  for (const name of diff.keyframes) assert.doesNotMatch(head,new RegExp(`\\b${name}\\b`),`removed @keyframes ${name} is not used`);
});

test('selectors removed in 5.4.4 match no element of the current card in any state',{timeout:600000},async()=>{
  const now=await renderHead();
  const kept=new Set(H.parseCss(now.css).rules.map(keyOf));
  const removed=FIXTURE.removed.filter(rule=>!kept.has(keyOf(rule)));
  assert.equal(removed.length,FIXTURE.removed.length,'no removed selector is back in the stylesheet');
  assert.deepEqual(unusedIn(now.snaps,removed),[]);
  for (const selector of ['.tab-button','#config-tab .baby-locked','[data-baby-undo-v544]','.baby-quick-toast[data-open]','ha-card[data-baby-variant="tile"] .baby-quick-panel'])
    assert.ok(H.selectorUsed(now.snaps,selector),`state coverage: ${selector}`);
});

test('negative: removing a rule the card uses is reported',{timeout:600000},async()=>{
  const rule='.tab-button[data-tab="history"] { min-width:44px; min-height:44px !important; }\n';
  assert.equal(head.split(rule).length,2,'rule present once');
  const now=await renderHead();
  const pruned=await collect(head.replace(rule,''),subset);
  const diff=H.diffCss(now.css,pruned.css);
  assert.deepEqual(diff.removed.map(keyOf),['|.tab-button[data-tab="history"]']);
  assert.deepEqual(unusedIn(now.snaps,diff.removed),['|.tab-button[data-tab="history"]']);
});

test('selector lists split on top-level commas only; invalid selectors are not masked',()=>{
  assert.deepEqual(H.splitSelectorList('a[title="x,y"], b:is(.c, .d), e[data-x=","]'),['a[title="x,y"]','b:is(.c, .d)','e[data-x=","]']);
  assert.deepEqual(H.parseCss('@media (max-width:600px){a,b{color:red}}@keyframes spin{from{opacity:0}to{opacity:1}}/* c{} */').rules.map(keyOf),['@media (max-width:600px)|a','@media (max-width:600px)|b']);
  assert.equal(H.reduceSelector(':host(.bento-dark) .x:hover::before').plain,'.x');
  assert.deepEqual(H.reduceSelector(':host(.bento-dark)').host,['.bento-dark']);
  assert.equal(H.reduceSelector('.a > :focus-visible').plain,'.a > *');
  assert.equal(H.reduceSelector('a[href^="http:"]:not(.b)').plain,'a[href^="http:"]');
  const {JSDOM}=H;const dom=new JSDOM('<div id=h></div>');const host=dom.window.document.getElementById('h');const root=host.attachShadow({mode:'open'});root.innerHTML='<style>.x{}</style><span class="x"></span>';
  const snaps=H.snapshot(dom.window.document);
  assert.equal(H.selectorUsed(snaps,'.x:hover'),true);
  assert.equal(H.selectorUsed(snaps,':host(.dark) .x'),false);
  assert.equal(H.selectorUsed(snaps,'.y'),false);
  assert.throws(()=>H.selectorUsed(snaps,'.x['));
  assert.throws(()=>H.selectorUsed(snaps,'.x >> ..y'));
  assert.throws(()=>H.splitSelectorList('a:is(.b, c'));
  dom.window.close();
});

// 5.4.2: without the integration the card draws itself as soon as discovery
// confirms that there is no backend. Since 5.4.0 the card no longer redraws on
// every Home Assistant update, so it used to stay on "Checking access…".
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { JSDOM } = require(require.resolve('jsdom', { paths: [process.cwd()] }));

const flush = () => new Promise(resolve => setTimeout(resolve, 0));

test('card without the integration leaves "Checking access…" and shows v4 records', async () => {
  const dom = new JSDOM('', { runScripts: 'dangerously', pretendToBeVisual: true, url: 'http://localhost/' });
  try {
    const now = Date.now();
    dom.window.localStorage.setItem('ha-tools-baby-tracker-children', JSON.stringify([{ name: 'Baby 1' }]));
    dom.window.localStorage.setItem('ha-tools-baby-tracker-0', JSON.stringify({
      feeding: { 'Baby 1': [{ type: 'bottle', time: '10:00', amount: '120', notes: 'QAFEED1', timestamp: now - 1800000 }] },
      lactation: {}, diapers: {}, sleep: {}, growth: {}, breastfeeding: [],
    }));
    dom.window.eval(readFileSync(join(process.cwd(), 'custom_components/ha_baby_tracker/www/ha-baby-tracker.js'), 'utf8'));
    const card = dom.window.document.createElement('ha-baby-tracker');
    card.setConfig({ type: 'custom:ha-baby-tracker' });
    dom.window.document.body.append(card);
    const calls = [];
    card.hass = {
      states: {}, language: 'en', locale: { language: 'en' }, user: { id: 'u1', is_admin: true, name: 'QA' },
      config: { state: 'RUNNING', components: ['frontend'] },
      connection: { subscribeMessage: async () => () => {} },
      callWS: async request => {
        calls.push(request.type);
        if (request.type === 'get_config') return { state: 'RUNNING', components: ['frontend'] };
        throw { code: 'unknown_command', message: 'Unknown command.' };
      },
    };
    for (let i = 0; i < 20 && !card._backendChecked; i++) await flush();
    await flush();
    assert.equal(card._backendChecked, true);
    assert.equal(card._backendAvailable, false);
    assert.ok(calls.includes('ha_baby_tracker/list_children'));
    const text = card.shadowRoot.textContent;
    assert.doesNotMatch(text, /Checking access/);
    assert.ok(card.shadowRoot.querySelector('[data-tab]'), 'tabs are drawn');
    assert.match(text, /QAFEED1|120/);
  } finally { dom.window.close(); }
});

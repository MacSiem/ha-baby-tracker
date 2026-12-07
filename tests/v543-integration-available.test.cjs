// 5.4.3: the integration is in the HACS catalog. The card on its own tells
// administrators about it: a closable note in the full card (per minor
// version) and one Home Assistant notification per minor version. With the
// integration, for household members and with the flag off nothing happens.
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { JSDOM } = require(require.resolve('jsdom', { paths: [process.cwd()] }));

const SOURCE = readFileSync(join(process.cwd(), 'custom_components/ha_baby_tracker/www/ha-baby-tracker.js'), 'utf8');
const FLAG = 'const INTEGRATION_AVAILABLE = true;';
const NOTE = '[data-baby-integration-info]';
const flush = () => new Promise(resolve => setTimeout(resolve, 0));
const settle = async () => { for (let i = 0; i < 40; i++) await flush(); };

// "Home Assistant" outlives page loads: its notifications and the calls seen.
function makeHa({ components = ['frontend'], admin = true } = {}) {
  const ha = { notifications: [], services: [], ws: [] };
  ha.hass = (language = 'en') => ({
    states: {}, language, locale: { language }, user: { id: admin ? 'admin' : 'member', is_admin: admin, name: 'QA' },
    config: { state: 'RUNNING', components },
    connection: { subscribeMessage: async () => () => {} },
    callService: async (domain, service, data) => {
      ha.services.push([domain, service, data]);
      if (domain === 'persistent_notification' && service === 'create') {
        ha.notifications = ha.notifications.filter(item => item.notification_id !== data.notification_id).concat([data]);
      }
    },
    callWS: async request => {
      ha.ws.push(request.type);
      if (request.type === 'get_config') return { state: 'RUNNING', components };
      if (request.type === 'persistent_notification/get') return ha.notifications.map(item => ({ ...item }));
      if (!components.includes('ha_baby_tracker')) throw { code: 'unknown_command', message: 'Unknown command.' };
      if (request.type === 'ha_baby_tracker/list_children') return { version: '5.4.3', children: [{ name: 'Ala', entry_id: 'e1', device_id: 'd1', date_of_birth: null }] };
      return {};
    },
  });
  return ha;
}

// One page load. `storage` carries this browser's localStorage between loads.
async function open(ha, { configs = [{}], language = 'en', storage = {}, flag = true, preview = false } = {}) {
  const dom = new JSDOM('', { runScripts: 'dangerously', pretendToBeVisual: true, url: 'http://localhost/lovelace/home' });
  const w = dom.window;
  for (const [key, value] of Object.entries(storage)) w.localStorage.setItem(key, value);
  w.console.debug = () => {};
  w.eval(flag ? SOURCE : SOURCE.replace(FLAG, 'const INTEGRATION_AVAILABLE = false;'));
  const cards = configs.map(config => {
    const card = w.document.createElement('ha-baby-tracker');
    card.setConfig({ type: 'custom:ha-baby-tracker', ...config });
    if (preview) card.preview = true;
    w.document.body.append(card);
    card.hass = ha.hass(language);
    return card;
  });
  await settle();
  const saved = {};
  for (let i = 0; i < w.localStorage.length; i++) { const key = w.localStorage.key(i); saved[key] = w.localStorage.getItem(key); }
  return { dom, w, cards, storage: saved, close: () => dom.window.close() };
}

const notificationCalls = ha => ({
  services: ha.services.length,
  ws: ha.ws.filter(type => type.startsWith('persistent_notification')).length,
});

test('source ships with the flag on', () => {
  assert.ok(SOURCE.includes(FLAG));
  assert.match(SOURCE, /const BABY_INTEGRATION_NOTIFICATION_ID = 'ha_baby_tracker_integration_available';/);
});

test('flag off: no note and no notification', async () => {
  const ha = makeHa();
  const page = await open(ha, { flag: false });
  try {
    assert.equal(page.cards[0]._backendChecked, true);
    assert.equal(page.cards[0].shadowRoot.querySelector(NOTE), null);
    assert.deepEqual(notificationCalls(ha), { services: 0, ws: 0 });
  } finally { page.close(); }
});

test('flag on, no integration, administrator: note with concrete features and exactly one notification', async () => {
  const ha = makeHa();
  // Two cards on the first page, then a second page in the same browser,
  // then a page in another browser (empty localStorage).
  const first = await open(ha, { configs: [{}, {}] });
  let note;
  try {
    for (const card of first.cards) assert.ok(card.shadowRoot.querySelector(NOTE), 'note in every full card');
    note = first.cards[0].shadowRoot.querySelector(NOTE);
    assert.equal(note.getAttribute('role'), 'note');
    assert.match(note.textContent, /The integration is available in HACS/);
    assert.match(note.textContent, /Only the integration provides/);
    assert.match(note.textContent, /shared by all devices and household members/);
    assert.match(note.textContent, /sidebar panel/);
    assert.match(note.textContent, /household access rules/);
    assert.match(note.textContent, /Further development and support continue in the integration/);
    assert.match(note.querySelector('a').href, /^https:\/\/github\.com\/MacSiem\/ha-baby-tracker#move-to-the-integration$/);
    assert.ok(note.querySelector('[data-baby-integration-info-close]'));
    assert.doesNotMatch(note.getAttribute('style'), /red|#ef4444|#dc2626|error-color/i, 'neutral colours');
    assert.ok(first.cards[0].shadowRoot.querySelector('[data-tab]'), 'the card itself still works');
  } finally { first.close(); }
  assert.equal(ha.notifications.length, 1);
  const [notification] = ha.notifications;
  assert.equal(notification.notification_id, 'ha_baby_tracker_integration_available');
  assert.equal(notification.title, 'Baby Tracker');
  assert.match(notification.message, /available in HACS/);
  assert.match(notification.message, /\(https:\/\/github\.com\/MacSiem\/ha-baby-tracker#move-to-the-integration\)$/);
  assert.deepEqual(ha.services.map(([domain, service]) => `${domain}.${service}`), ['persistent_notification.create']);
  assert.equal(first.storage['ha-baby-tracker-integration-notified'], '5.4');

  const callsBefore = notificationCalls(ha);
  const second = await open(ha, { storage: first.storage });
  try { assert.ok(second.cards[0].shadowRoot.querySelector(NOTE), 'note stays until closed'); } finally { second.close(); }
  assert.deepEqual(notificationCalls(ha), callsBefore, 'same browser, same minor version: no call at all');

  const other = await open(ha);
  other.close();
  assert.equal(ha.services.length, 1, 'another browser finds the notification and creates none');
  assert.equal(ha.notifications.length, 1);
});

test('closing the note keeps it closed for this minor version and it returns after a minor update', async () => {
  const ha = makeHa();
  const page = await open(ha);
  let storage;
  try {
    const card = page.cards[0];
    card.shadowRoot.querySelector('[data-baby-integration-info-close]').click();
    await settle();
    assert.equal(card.shadowRoot.querySelector(NOTE), null);
    assert.ok(card.shadowRoot.querySelector('[data-tab]'));
    assert.equal(page.w.localStorage.getItem('ha-baby-tracker-integration-info-closed'), '5.4');
    storage = { ...page.storage, 'ha-baby-tracker-integration-info-closed': '5.4' };
  } finally { page.close(); }
  const again = await open(ha, { storage });
  try { assert.equal(again.cards[0].shadowRoot.querySelector(NOTE), null, 'closed for 5.4'); } finally { again.close(); }
  const updated = await open(ha, { storage: { ...storage, 'ha-baby-tracker-integration-info-closed': '5.3' } });
  try { assert.ok(updated.cards[0].shadowRoot.querySelector(NOTE), 'back after a minor update'); } finally { updated.close(); }
});

test('Polish wording and README anchor', async () => {
  const ha = makeHa();
  const page = await open(ha, { language: 'pl' });
  try {
    const note = page.cards[0].shadowRoot.querySelector(NOTE);
    assert.match(note.textContent, /Tylko ona daje/);
    assert.match(note.textContent, /Dalszy rozwój i wsparcie są w integracji/);
    assert.match(note.querySelector('a').href, /#przej%C5%9Bcie-na-integracj%C4%99$/);
    assert.equal(note.querySelector('[data-baby-integration-info-close]').getAttribute('aria-label'), 'Zamknij');
  } finally { page.close(); }
  assert.match(ha.notifications[0].message, /Integracja Baby Tracker jest dostępna w HACS/);
  assert.match(ha.notifications[0].message, /#przej%C5%9Bcie-na-integracj%C4%99\)$/);
});

test('Tile and Compact never show the note; the editor preview calls nothing', async () => {
  const ha = makeHa();
  const page = await open(ha, { configs: [{ variant: 'tile' }, { variant: 'compact' }, { compact: true }] });
  try {
    for (const card of page.cards) {
      assert.equal(card._backendChecked, true);
      assert.equal(card.shadowRoot.querySelector(NOTE), null, card.config.variant || 'compact: true');
    }
  } finally { page.close(); }
  const previewHa = makeHa();
  const preview = await open(previewHa, { preview: true });
  try { assert.equal(preview.cards[0].shadowRoot.querySelector(NOTE), null); } finally { preview.close(); }
  assert.deepEqual(notificationCalls(previewHa), { services: 0, ws: 0 });
});

test('with the integration: no note and no notification', async () => {
  const ha = makeHa({ components: ['frontend', 'ha_baby_tracker'] });
  const page = await open(ha);
  try {
    assert.equal(page.cards[0]._backendAvailable, true);
    assert.equal(page.cards[0].shadowRoot.querySelector(NOTE), null);
  } finally { page.close(); }
  assert.ok(ha.ws.includes('ha_baby_tracker/list_children'));
  assert.deepEqual(notificationCalls(ha), { services: 0, ws: 0 });
});

test('household member: no note and no service call', async () => {
  const ha = makeHa({ admin: false });
  const page = await open(ha, { configs: [{}, { variant: 'compact' }] });
  try {
    assert.equal(page.cards[0]._backendChecked, true);
    for (const card of page.cards) assert.equal(card.shadowRoot.querySelector(NOTE), null);
    assert.ok(page.cards[0].shadowRoot.querySelector('[data-tab]'), 'the card works for household members');
  } finally { page.close(); }
  assert.deepEqual(notificationCalls(ha), { services: 0, ws: 0 });
  assert.deepEqual(ha.services, []);
});

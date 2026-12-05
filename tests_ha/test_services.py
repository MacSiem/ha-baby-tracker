"""Automation services share the card's command path, rules and events."""
from datetime import timedelta

import pytest
import voluptuous as vol
from homeassistant.core import Context, callback
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.ha_baby_tracker.commands import Actor, BabyCommands
from custom_components.ha_baby_tracker.const import DOMAIN, EVENT_ENTRY_ADDED
from tests_ha.test_frontend import _setup


def _events(hass):
    seen = []

    @callback
    def record(event):
        seen.append(dict(event.data))
    hass.bus.async_listen(EVENT_ENTRY_ADDED, record)
    return seen


async def _parent(hass):
    return await hass.auth.async_create_user('QA parent', group_ids=['system-users'])


async def _restrict(hass, entry, admin, feature):
    command = BabyCommands(hass, hass.data[DOMAIN]['stores'][entry.entry_id])
    current = await command.storage.async_get_feature_access()
    await command.save_policy(Actor(admin.id), {'schema': 1, 'features': {
        feature: {'read': {'mode': 'admin'}, 'execute': {'mode': 'admin'}}}},
        expected_revision=current['revision'])


async def _call(hass, service, data, user=None, *, response=False):
    return await hass.services.async_call(DOMAIN, service, data, blocking=True,
        context=Context(user_id=user.id if user else None), return_response=response)


async def test_services_are_registered_with_responses(hass):
    await _setup(hass)
    for service in ('log_growth', 'start_timer', 'stop_timer', 'undo_last'):
        assert hass.services.has_service(DOMAIN, service)
    from homeassistant.core import SupportsResponse
    assert hass.services.supports_response(DOMAIN, 'log_growth') is SupportsResponse.OPTIONAL
    assert hass.services.supports_response(DOMAIN, 'stop_timer') is SupportsResponse.OPTIONAL
    assert hass.services.supports_response(DOMAIN, 'undo_last') is SupportsResponse.OPTIONAL
    assert hass.services.supports_response(DOMAIN, 'start_timer') is SupportsResponse.NONE


async def test_log_growth_saves_card_shaped_records_and_fires_event(hass, hass_admin_user):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    seen = _events(hass)
    result = await _call(hass, 'log_growth', {'weight': 4.25, 'length': 55.5,
        'head_circumference': 37, 'date': '2026-11-30'}, hass_admin_user, response=True)
    await hass.async_block_till_done()
    rows = (await storage.async_get_state())['growth']
    assert [(row['type'], row['value'], row['date']) for row in rows] == [
        ('weight', 4.25, '2026-11-30'), ('height', 55.5, '2026-11-30'), ('headCirc', 37.0, '2026-11-30')]
    assert all(isinstance(row['timestamp'], int) and row['id'] for row in rows)
    assert result == {'entry_id': entry.entry_id, 'records': [
        {'category': 'growth', 'record_id': row['id'], 'type': row['type']} for row in rows]}
    assert seen == [{'entry_id': entry.entry_id, 'category': 'growth', 'operation': 'added'}]
    # One measurement is enough; the date defaults to today. Automations
    # (no user) may log with the default household policy.
    await _call(hass, 'log_growth', {'weight': '4.3'})
    last = (await storage.async_get_state())['growth'][-1]
    assert (last['type'], last['value'], last['date']) == ('weight', 4.3, dt_util.now().date().isoformat())


@pytest.mark.parametrize('data', [
    {},                                  # no measurement
    {'weight': 0},                       # not positive
    {'weight': -3},
    {'length': 251},                     # above the limit
    {'head_circumference': 'big'},
    {'weight': 4, 'date': 'yesterday'},
    {'weight': 4, 'unknown': 1},
])
async def test_log_growth_rejects_invalid_input(hass, hass_admin_user, data):
    entry = await _setup(hass)
    with pytest.raises(vol.Invalid):
        await _call(hass, 'log_growth', data, hass_admin_user)
    assert (await hass.data[DOMAIN]['stores'][entry.entry_id].async_get_state())['growth'] == []


async def test_log_growth_rejects_future_date_and_unknown_child(hass, hass_admin_user):
    entry = await _setup(hass)
    tomorrow = (dt_util.now().date() + timedelta(days=1)).isoformat()
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, 'log_growth', {'weight': 4, 'date': tomorrow}, hass_admin_user)
    assert err.value.translation_key == 'future_date'
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, 'log_growth', {'weight': 4, 'child': 'Nobody'}, hass_admin_user)
    assert err.value.translation_key == 'invalid_request'
    assert (await hass.data[DOMAIN]['stores'][entry.entry_id].async_get_state())['growth'] == []


async def test_log_growth_follows_child_feature_policy(hass, hass_admin_user):
    entry = await _setup(hass)
    await _restrict(hass, entry, hass_admin_user, 'growth')
    parent = await _parent(hass)
    with pytest.raises(Unauthorized):
        await _call(hass, 'log_growth', {'weight': 4}, parent)
    # Automations cannot pass an admin-only rule either.
    with pytest.raises(Unauthorized):
        await _call(hass, 'log_growth', {'weight': 4})
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    assert (await storage.async_get_state())['growth'] == []
    await _call(hass, 'log_growth', {'weight': 4}, hass_admin_user)
    assert len((await storage.async_get_state())['growth']) == 1


async def test_sleep_and_breastfeeding_timers_start_and_stop_like_the_card(hass, hass_admin_user):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    seen = _events(hass)
    await _call(hass, 'start_timer', {'timer': 'sleep'}, hass_admin_user)
    first = (await storage.async_get_state())['running_timers']['sleep']
    assert first and first['startTime']
    await _call(hass, 'start_timer', {'timer': 'sleep'}, hass_admin_user)
    assert (await storage.async_get_state())['running_timers']['sleep'] == first
    result = await _call(hass, 'stop_timer', {'timer': 'sleep'}, hass_admin_user, response=True)
    state = await storage.async_get_state()
    assert state['running_timers']['sleep'] is None and len(state['sleep']) == 1
    assert result == {'entry_id': entry.entry_id, 'category': 'sleep', 'record_id': state['sleep'][0]['id']}

    await _call(hass, 'start_timer', {'timer': 'breastfeeding', 'side': 'right'}, hass_admin_user)
    assert (await storage.async_get_state())['running_timers']['bf']['side'] == 'right'
    result = await _call(hass, 'stop_timer', {'timer': 'breastfeeding'}, hass_admin_user, response=True)
    state = await storage.async_get_state()
    assert state['running_timers']['bf'] is None and state['bf_sessions'][0]['side'] == 'right'
    assert result['category'] == 'bf_sessions'
    await hass.async_block_till_done()
    assert [(item['category'], item['operation']) for item in seen] == [
        ('running_timers', 'timer_started'), ('running_timers', 'timer_started'), ('sleep', 'added'),
        ('running_timers', 'timer_started'), ('bf_sessions', 'added')]
    # The native sleep entities follow the service-driven timer.
    from homeassistant.helpers import entity_registry as er
    sleeping = er.async_get(hass).async_get_entity_id('binary_sensor', DOMAIN, f'{entry.entry_id}_sleeping')
    await _call(hass, 'start_timer', {'timer': 'sleep'})
    await hass.async_block_till_done()
    assert hass.states.get(sleeping).state == 'on'


async def test_timer_services_reject_invalid_input(hass, hass_admin_user):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    with pytest.raises(vol.Invalid):
        await _call(hass, 'start_timer', {'timer': 'nap'}, hass_admin_user)
    with pytest.raises(vol.Invalid):
        await _call(hass, 'start_timer', {'timer': 'breastfeeding', 'side': 'both'}, hass_admin_user)
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, 'start_timer', {'timer': 'sleep', 'side': 'left'}, hass_admin_user)
    assert err.value.translation_key == 'side_without_breastfeeding'
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, 'stop_timer', {'timer': 'sleep'}, hass_admin_user)
    assert err.value.translation_key == 'timer_not_running'
    state = await storage.async_get_state()
    assert state['running_timers'] == {'sleep': None, 'bf': None} and state['sleep'] == []


async def test_timer_services_follow_child_feature_policy(hass, hass_admin_user):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    await _call(hass, 'start_timer', {'timer': 'sleep'}, hass_admin_user)
    await _restrict(hass, entry, hass_admin_user, 'sleep')
    parent = await _parent(hass)
    with pytest.raises(Unauthorized):
        await _call(hass, 'stop_timer', {'timer': 'sleep'}, parent)
    with pytest.raises(Unauthorized):
        await _call(hass, 'start_timer', {'timer': 'sleep'}, parent)
    state = await storage.async_get_state()
    assert state['running_timers']['sleep'] is not None and state['sleep'] == []


async def test_undo_last_removes_newest_save_from_any_writer(hass, hass_admin_user, hass_ws_client):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    await _call(hass, 'log_diaper', {'type': 'wet'}, hass_admin_user)
    await _call(hass, 'log_growth', {'weight': 4, 'length': 55}, hass_admin_user)
    client = await hass_ws_client(hass)
    await client.send_json({'id': 1, 'type': f'{DOMAIN}/add_entry', 'entry_id': entry.entry_id,
        'category': 'feeding', 'entry': {'type': 'bottle', 'amount': '90'}})
    assert (await client.receive_json())['success']
    seen = _events(hass)

    result = await _call(hass, 'undo_last', {}, hass_admin_user, response=True)
    state = await storage.async_get_state()
    assert state['feeding'] == [] and len(state['growth']) == 2 and len(state['diapers']) == 1
    assert result['removed'][0]['category'] == 'feeding'
    # A two-measurement save is one save and is undone together.
    result = await _call(hass, 'undo_last', {}, hass_admin_user, response=True)
    assert sorted(item['category'] for item in result['removed']) == ['growth', 'growth']
    assert (await storage.async_get_state())['growth'] == []
    await hass.async_block_till_done()
    assert seen == [{'entry_id': entry.entry_id, 'category': 'feeding', 'operation': 'deleted'},
                    {'entry_id': entry.entry_id, 'category': 'growth', 'operation': 'deleted'}]


async def test_undo_last_category_filter_skips_removed_records_and_ends_at_restart(hass, hass_admin_user):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    await _call(hass, 'log_diaper', {'type': 'wet'}, hass_admin_user)
    await _call(hass, 'log_diaper', {'type': 'dirty'}, hass_admin_user)
    await _call(hass, 'log_feeding', {'type': 'bottle'}, hass_admin_user)
    # The newest diaper was already removed elsewhere (for example in the diary).
    newest = (await storage.async_get_state())['diapers'][-1]['id']
    assert await storage.async_delete_entry('diapers', newest)
    await _call(hass, 'undo_last', {'category': 'diapers'}, hass_admin_user)
    state = await storage.async_get_state()
    assert state['diapers'] == [] and len(state['feeding']) == 1
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, 'undo_last', {'category': 'diapers'}, hass_admin_user)
    assert err.value.translation_key == 'nothing_to_undo'
    with pytest.raises(vol.Invalid):
        await _call(hass, 'undo_last', {'category': 'running_timers'}, hass_admin_user)
    # Only saves since start are remembered: after a reload nothing is undone.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError):
        await _call(hass, 'undo_last', {}, hass_admin_user)
    assert len((await hass.data[DOMAIN]['stores'][entry.entry_id].async_get_state())['feeding']) == 1


async def test_undo_last_follows_child_feature_policy_and_child_isolation(hass, hass_admin_user):
    entry = await _setup(hass)
    other = await _setup(hass, 'Second')
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    await _call(hass, 'log_diaper', {'type': 'wet', 'entry_id': entry.entry_id}, hass_admin_user)
    await _restrict(hass, entry, hass_admin_user, 'diapers')
    parent = await _parent(hass)
    with pytest.raises(Unauthorized):
        await _call(hass, 'undo_last', {'entry_id': entry.entry_id}, parent)
    with pytest.raises(Unauthorized):
        await _call(hass, 'undo_last', {'entry_id': entry.entry_id})
    assert len((await storage.async_get_state())['diapers']) == 1
    # Another child's saves are never undone through this child, and vice versa.
    with pytest.raises(ServiceValidationError):
        await _call(hass, 'undo_last', {'entry_id': other.entry_id}, hass_admin_user)
    await _call(hass, 'undo_last', {'child': 'Demo'}, hass_admin_user)
    assert (await storage.async_get_state())['diapers'] == []


def test_services_yaml_uses_translations_for_every_field_in_en_and_pl():
    import json
    from pathlib import Path
    import yaml
    from homeassistant.helpers import selector
    root = Path(__file__).resolve().parents[1] / 'custom_components' / DOMAIN
    services = yaml.safe_load((root / 'services.yaml').read_text(encoding='utf-8'))
    assert {'log_growth', 'start_timer', 'stop_timer', 'undo_last'} <= set(services)
    for lang in ('en', 'pl'):
        strings = json.loads((root / 'translations' / f'{lang}.json').read_text(encoding='utf-8'))
        for name, spec in services.items():
            assert 'name' not in spec and 'description' not in spec, name
            text = strings['services'][name]
            assert text['name'] and text['description']
            for field, field_spec in spec['fields'].items():
                assert 'name' not in field_spec and 'description' not in field_spec, (name, field)
                assert text['fields'][field]['name'] and text['fields'][field]['description'], (lang, name, field)
                selector.validate_selector(field_spec['selector'])
                key = field_spec['selector'].get('select', {}).get('translation_key')
                if key:
                    assert set(strings['selector'][key]['options']) == set(field_spec['selector']['select']['options'])
        import re
        used = set(re.findall(r'translation_key="(\w+)"', (root / '__init__.py').read_text(encoding='utf-8')))
        assert {'invalid_request', 'invalid_time', 'end_before_start', 'sleep_action_required'} <= used
        for key in used | {'invalid_request', 'nothing_to_undo', 'timer_not_running', 'future_date', 'side_without_breastfeeding'}:
            assert strings['exceptions'][key]['message'], (lang, key)
        assert '{value}' in strings['exceptions']['invalid_time']['message']


def test_readme_examples_use_only_existing_actions_fields_and_entities():
    import re
    from pathlib import Path
    import yaml
    root = Path(__file__).resolve().parents[1]
    services = yaml.safe_load((root / 'custom_components' / DOMAIN / 'services.yaml').read_text(encoding='utf-8'))
    readme = (root / 'README.md').read_text(encoding='utf-8')
    used = set()
    for block in re.findall(r'```yaml\n(.*?)```', readme, re.S):
        def walk(node):
            if isinstance(node, dict):
                action = node.get('action') or node.get('service')
                if isinstance(action, str) and action.startswith(f'{DOMAIN}.'):
                    name = action.split('.', 1)[1]
                    assert name in services, name
                    assert set(node.get('data', {})) <= set(services[name]['fields']), (name, node.get('data'))
                    used.add(name)
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(yaml.safe_load(block))
    assert used == set(services)
    keys = {'last_feeding', 'since_last_feeding', 'feedings_today', 'last_diaper', 'diapers_today',
            'sleep_today', 'sleeping', 'sleep_timer', 'wet_diaper', 'dirty_diaper', 'entry'}
    mentioned = set(re.findall(r'`(?:sensor|binary_sensor|switch|button|event)\.baby_1_(\w+)`', readme))
    # The one Polish example is checked by test_entity_ids_follow_the_home_assistant_language.
    mentioned.discard('od_ostatniego_karmienia')
    assert mentioned and mentioned <= keys, mentioned - keys
    assert 'English entity name' not in readme
    assert EVENT_ENTRY_ADDED in readme


async def test_readme_entity_ids_match_a_child_named_baby_1(hass):
    from homeassistant.helpers import entity_registry as er
    entry = await _setup(hass, 'Baby 1')
    ids = {item.entity_id for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert ids == {'sensor.baby_1_last_feeding', 'sensor.baby_1_since_last_feeding', 'sensor.baby_1_feedings_today',
                   'sensor.baby_1_last_diaper', 'sensor.baby_1_diapers_today', 'sensor.baby_1_sleep_today',
                   'binary_sensor.baby_1_sleeping', 'switch.baby_1_sleep_timer', 'button.baby_1_wet_diaper',
                   'button.baby_1_dirty_diaper', 'event.baby_1_entry'}


async def test_legacy_actions_report_bad_input_as_translated_errors(hass, hass_admin_user, hass_ws_client, caplog):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    cases = [
        ('log_feeding', {'child': 'Nobody', 'type': 'bottle'}, 'invalid_request'),
        ('log_feeding', {'type': 'bottle', 'device_id': 'not-a-device'}, 'invalid_request'),
        ('log_feeding', {'type': 'bottle', 'time': '25:99'}, 'invalid_time'),
        ('log_diaper', {'child': 'Nobody', 'type': 'wet'}, 'invalid_request'),
        ('log_diaper', {'type': 'wet', 'time': '25:99'}, 'invalid_time'),
        ('log_diaper', {'type': 'wet', 'time': '2026-13-45T07:00'}, 'invalid_time'),
        ('log_sleep', {}, 'sleep_action_required'),
        ('log_sleep', {'child': 'Nobody', 'action': 'start'}, 'invalid_request'),
        ('log_sleep', {'action': 'start', 'start': '25:99'}, 'invalid_time'),
        ('log_sleep', {'start': '2026-12-01T10:00:00+00:00', 'end': '2026-12-01T09:00:00+00:00'}, 'end_before_start'),
        ('log_sleep', {'action': 'stop'}, 'timer_not_running'),
    ]
    for service, data, key in cases:
        with pytest.raises(ServiceValidationError) as err:
            await _call(hass, service, data, hass_admin_user)
        assert err.value.translation_domain == DOMAIN, (service, data)
        assert err.value.translation_key == key, (service, data)
    state = await storage.async_get_state()
    assert state['feeding'] == state['diapers'] == state['sleep'] == []
    assert state['running_timers'].get('sleep') is None
    # The UI shows a validation error, not "Unknown error", and nothing is logged as unexpected.
    client = await hass_ws_client(hass)
    await client.send_json({'id': 1, 'type': 'call_service', 'domain': DOMAIN, 'service': 'log_feeding',
                            'service_data': {'child': 'Nobody', 'type': 'bottle'}})
    response = await client.receive_json()
    assert not response['success']
    assert response['error']['code'] == 'service_validation_error'
    assert response['error']['translation_key'] == 'invalid_request'
    assert 'Unexpected exception' not in caplog.text
    assert 'Error executing service' not in caplog.text


async def test_legacy_actions_still_save_with_valid_input(hass, hass_admin_user):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    await _call(hass, 'log_feeding', {'type': 'bottle', 'amount': 90, 'time': '07:30'}, hass_admin_user)
    await _call(hass, 'log_diaper', {'child': 'Demo', 'type': 'both'}, hass_admin_user)
    await _call(hass, 'log_sleep', {'start': '2026-12-01T09:00:00+00:00', 'end': '2026-12-01T10:00:00+00:00'}, hass_admin_user)
    await _call(hass, 'log_sleep', {'action': 'start'}, hass_admin_user)
    await _call(hass, 'log_sleep', {'action': 'stop'}, hass_admin_user)
    state = await storage.async_get_state()
    assert [item['time'] for item in state['feeding']] == ['07:30']
    assert [item['type'] for item in state['diapers']] == ['both']
    assert len(state['sleep']) == 2
    assert state['running_timers'].get('sleep') is None


@pytest.mark.parametrize(('service', 'feature', 'data'), [
    ('log_diaper', 'diapers', {'type': 'wet'}),
    ('log_feeding', 'feeding', {'type': 'bottle'}),
    ('log_sleep', 'sleep', {'action': 'start'}),
])
async def test_legacy_actions_follow_child_feature_policy(hass, hass_admin_user, service, feature, data):
    entry = await _setup(hass)
    storage = hass.data[DOMAIN]['stores'][entry.entry_id]
    await _restrict(hass, entry, hass_admin_user, feature)
    parent = await _parent(hass)
    with pytest.raises(Unauthorized):
        await _call(hass, service, data, parent)
    with pytest.raises(Unauthorized):
        await _call(hass, service, data)
    state = await storage.async_get_state()
    assert state['feeding'] == state['diapers'] == state['sleep'] == []
    assert state['running_timers'].get('sleep') is None
    await _call(hass, service, data, hass_admin_user)


async def test_list_children_finds_the_child_device_without_iterating_the_registry(hass, hass_ws_client, monkeypatch):
    from pathlib import Path
    from homeassistant.helpers import device_registry as dr
    entry = await _setup(hass)
    registry = dr.async_get(hass)
    if hasattr(registry, 'async_get_device_by_identifier'):
        device = registry.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    else:
        device = registry.async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    assert device is not None
    # HA deprecates using device_registry.devices as a mapping (removed in 2027.9).
    items = type(dr.async_get(hass).devices)

    def forbidden(*_args, **_kwargs):
        raise AssertionError('device_registry.devices used as a mapping')
    for name in ('values', 'items', 'keys', '__iter__'):
        monkeypatch.setattr(items, name, forbidden, raising=False)
    client = await hass_ws_client(hass)
    await client.send_json({'id': 1, 'type': f'{DOMAIN}/list_children'})
    response = await client.receive_json()
    monkeypatch.undo()
    assert response['success'], response
    assert [child['device_id'] for child in response['result']['children']] == [device.id]
    root = Path(__file__).resolve().parents[1] / 'custom_components' / DOMAIN
    for source in root.glob('*.py'):
        text = source.read_text(encoding='utf-8')
        assert '.devices.values(' not in text, source.name
        assert text.count('async_get_device(identifiers') == text.count('async_get_device_by_identifier'), source.name


async def test_since_last_feeding_shows_whole_minutes_and_keeps_the_exact_value(hass, hass_admin_user):
    from datetime import datetime, timezone
    from homeassistant.helpers import entity_registry as er
    entry = await _setup(hass)
    registry = er.async_get(hass)
    since = registry.async_get_entity_id('sensor', DOMAIN, f'{entry.entry_id}_since_last_feeding')
    sleep = registry.async_get_entity_id('sensor', DOMAIN, f'{entry.entry_id}_sleep_today')
    assert registry.async_get(since).options['sensor']['suggested_display_precision'] == 0
    assert registry.async_get(sleep).options['sensor']['suggested_display_precision'] == 2
    fed = dt_util.now() - timedelta(minutes=47, seconds=58)
    await _call(hass, 'log_feeding', {'type': 'bottle', 'time': fed.astimezone(timezone.utc).isoformat()}, hass_admin_user)
    await hass.async_block_till_done()
    value = float(hass.states.get(since).state)
    assert 47 < value < 49
    assert value != round(value)  # native value is not rounded


async def test_entity_ids_follow_the_home_assistant_language(hass):
    """README: IDs are generated in the HA language, e.g. Polish."""
    from homeassistant.helpers import entity_registry as er
    hass.config.language = 'pl'
    entry = await _setup(hass, 'Baby 1')
    ids = {item.entity_id for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert 'sensor.baby_1_od_ostatniego_karmienia' in ids
    assert 'sensor.baby_1_since_last_feeding' not in ids

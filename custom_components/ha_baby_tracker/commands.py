"""One child command boundary for cards, services and native entity actions."""
from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy

from .feature_access import default_feature_access, effective_feature_capabilities, feature_access_allowed
from .model import CATEGORIES, entry_timestamp_ms

DOMAIN = 'ha_baby_tracker'


class NothingToUndo(Exception):
    """No remembered save of this child (and category) still exists."""


@dataclass(frozen=True)
class Actor:
    """Server-created identity. Only a real HA service context may be system."""
    user_id: str | None
    system: bool = False


def native_entity_ids(hass, entry_id):
    from homeassistant.helpers import entity_registry as er
    registry = er.async_get(hass)
    return [entry.entity_id for entry in er.async_entries_for_config_entry(registry, entry_id)]


def may_read_child(hass, entry_id, user):
    """Home Assistant's own rights of this user to the child's entities."""
    ids = native_entity_ids(hass, entry_id)
    if not ids:
        return user.permissions.access_all_entities('read')
    return all(user.permissions.check_entity(eid, 'read') for eid in ids)


class BabyCommands:
    """Keep policy changes and admitted mutations in one per-child lane."""
    def __init__(self, hass, storage):
        self.hass, self.storage = hass, storage
        self.entry_id = storage.entry_id

    def _current(self):
        return (self.hass.data.get(DOMAIN, {}).get('stores', {}).get(self.entry_id) is self.storage
                and self.hass.state != 'stopping')

    async def _guard(self, actor, features, operation, snapshot, *, admin=False):
        if not isinstance(actor, Actor) or not self._current():
            raise PermissionError('Baby access unavailable')
        if actor.system:
            # HA server automations carry no individual identity. They retain
            # legacy household actions only; selected-user/admin grants cannot
            # be impersonated by choosing a service payload user_id.
            if actor.user_id is not None or admin or operation != 'execute':
                raise PermissionError('Baby automation access unavailable')
            user = None
        else:
            if not isinstance(actor.user_id, str) or not actor.user_id:
                raise PermissionError('An authenticated user is required')
            user = await self.hass.auth.async_get_user(actor.user_id)
            if user is None or user.is_active is not True:
                raise PermissionError('Baby access unavailable')
        current = await self.storage.async_get_feature_access()
        if (not self._current() or current['status'] != 'ready'
                or current['revision'] != snapshot['revision']):
            raise PermissionError('Baby access changed')
        if admin:
            if user is None or user.is_active is not True or user.is_admin is not True:
                raise PermissionError('Administrator required')
            return user
        policy = current['policy']
        for feature in features:
            if actor.system:
                rule = policy.get('features', {}).get(feature, {}).get(operation, {})
                if rule.get('mode', 'inherit') not in ('inherit', 'household'):
                    raise PermissionError('Baby automation requires household access')
                uid, active, is_admin = '__ha_automation__', True, False
            else:
                uid, active, is_admin = user.id, user.is_active, user.is_admin
            if not feature_access_allowed(policy, feature, operation,
                    user_id=uid, is_active=active, is_admin=is_admin):
                raise PermissionError('Baby feature access denied')
        if user is not None:
            # HA's entity registry and permissions remain the resource authority.
            # Until an entity exists, a restricted actor has no grantable source.
            native_operation = 'control' if operation == 'execute' else 'read'
            ids = native_entity_ids(self.hass, self.entry_id)
            if (not ids and not user.permissions.access_all_entities(native_operation)
                    or any(not user.permissions.check_entity(eid, native_operation) for eid in ids)):
                raise PermissionError('Baby resource access denied')
        return user

    async def _mutate(self, actor, features, action):
        async with self.storage.command_lock:
            policy = await self.storage.async_get_feature_access()
            async def before_save():
                await self._guard(actor, features, 'execute', policy)
            await before_save()
            result = await action(before_save)
            await before_save()
            # Execute and read are independent grants. A successful command
            # must never return pre-existing record/timer fields to an actor
            # who may perform the action but cannot read that feature.
            try:
                await self._guard(actor, features, 'read', policy)
            except PermissionError:
                return _redact_result(result)
            return result

    async def add_entry(self, actor, category, entry):
        return await self._mutate(actor, [_feature(category)],
            lambda guard: self.storage.async_add_entry(category, entry, before_save=guard))

    async def add_entries(self, actor, entries):
        return await self._mutate(actor, [_feature(item['category']) for item in entries],
            lambda guard: self.storage.async_add_entries(entries, before_save=guard))

    async def update_entry(self, actor, category, record_id, entry):
        return await self._mutate(actor, [_feature(category)],
            lambda guard: self.storage.async_update_entry(category, record_id, entry, before_save=guard))

    async def delete_entry(self, actor, category, record_id):
        return await self._mutate(actor, [_feature(category)],
            lambda guard: self.storage.async_delete_entry(category, record_id, before_save=guard))

    async def timer_start(self, actor, kind, *, start_ms, side=None):
        return await self._mutate(actor, [_timer_feature(kind)],
            lambda guard: self.storage.async_start_timer(kind, start_ms=start_ms, side=side, before_save=guard))

    async def timer_stop(self, actor, kind, *, end_ms, only_if_running=False):
        return await self._mutate(actor, [_timer_feature(kind)],
            lambda guard: self.storage.async_stop_timer(kind, end_ms=end_ms, before_save=guard, **({'only_if_running': True} if only_if_running else {})))

    async def undo_last(self, actor, category=None):
        """Remove the newest remembered save (optionally of one category).

        A save of a linked pair (for example a breastfeed and its lactation
        record) is removed together. Returns only (category, id) receipts.
        """
        async with self.storage.command_lock:
            policy = await self.storage.async_get_feature_access()
            await self._guard(actor, [_feature(category)] if category else [], 'execute', policy)
            records = await self.storage.async_last_saved(category)
            if not records:
                raise NothingToUndo('Nothing to undo')
            features = list(dict.fromkeys(_feature(name) for name, _ in records))

            async def guard():
                await self._guard(actor, features, 'execute', policy)
            await guard()
            removed = await self.storage.async_delete_records(records, before_save=guard)
            await guard()
            return [{'category': name, 'id': record_id} for name, record_id in removed]

    async def get_data(self, actor, category, *, since=None):
        feature = _feature(category)
        async with self.storage.command_lock:
            policy = await self.storage.async_get_feature_access()
            await self._guard(actor, [feature], 'read', policy)
            state = await self.storage.async_read_state()
            # Saved records are flat; one shallow copy each keeps the reply detached.
            data = [dict(row) if isinstance(row, dict) else row for row in state[category]]
            if since is not None:
                from .storage import _parse_since_ms
                stamp = _parse_since_ms(str(since))
                if stamp is not None:
                    data = [row for row in data if (entry_timestamp_ms(row) or 0) >= stamp]
            timers = {}
            for kind in ('sleep', 'bf'):
                try:
                    await self._guard(actor, [_timer_feature(kind)], 'read', policy)
                    timers[kind] = deepcopy(state['running_timers'].get(kind))
                except PermissionError:
                    timers[kind] = None
            await self._guard(actor, [feature], 'read', policy)
            return {'entry_id': self.entry_id, 'category': category, 'data': data,
                    'running_timers': timers}

    async def get_export(self, actor):
        """One detached export snapshot, admitted by export and category reads."""
        async with self.storage.command_lock:
            policy = await self.storage.async_get_feature_access()
            user = await self._guard(actor, ['export'], 'read', policy)
            admitted = [category for category in CATEGORIES
                if feature_access_allowed(policy['policy'], _feature(category), 'read',
                    user_id=user.id, is_active=user.is_active, is_admin=user.is_admin)]
            state = await self.storage.async_read_state()
            data = {category: deepcopy(state.get(category, [])) for category in admitted}
            timers = {kind: deepcopy(state.get('running_timers', {}).get(kind))
                if _timer_feature(kind) in {_feature(c) for c in admitted} else None
                for kind in ('sleep', 'bf')}
            # Policy, identity, entry lifetime and HA resource ACL can change
            # while storage loads. Never disclose any snapshot after revocation.
            await self._guard(actor, ['export', *dict.fromkeys(_feature(c) for c in admitted)], 'read', policy)
            return {'entry_id': self.entry_id, 'revision': policy['revision'],
                    'data': data, 'running_timers': timers,
                    'omitted_categories': [c for c in CATEGORIES if c not in admitted]}

    def project_capabilities(self, user, revision):
        """Final no-await disclosure guard after multi-child discovery IO."""
        state = self.storage._policy_data
        if (not self._current() or user is None or user.is_active is not True
                or not isinstance(state, dict) or state.get('revision') != revision):
            raise PermissionError('Baby access changed')
        if not may_read_child(self.hass, self.entry_id, user):
            raise PermissionError('Baby resource access denied')
        result = effective_feature_capabilities(state['policy'], user_id=user.id,
            is_active=user.is_active, is_admin=user.is_admin)
        return {'revision': revision, 'features': result, 'can_manage': user.is_admin is True}

    async def capabilities(self, actor):
        policy = await self.storage.async_get_feature_access()
        user = await self._guard(actor, [], 'read', policy)
        return self.project_capabilities(user, policy['revision'])

    async def get_policy(self, actor):
        policy = await self.storage.async_get_feature_access()
        # Invalid configuration must still be repairable by a current admin.
        await self._admin(actor)
        return policy

    async def _admin(self, actor):
        if not isinstance(actor, Actor) or actor.system or not actor.user_id or not self._current():
            raise PermissionError('Administrator required')
        user = await self.hass.auth.async_get_user(actor.user_id)
        if user is None or user.is_active is not True or user.is_admin is not True or not self._current():
            raise PermissionError('Administrator required')

    async def save_policy(self, actor, policy, *, expected_revision):
        async with self.storage.command_lock:
            await self._admin(actor)
            return await self.storage.async_save_feature_access(policy,
                expected_revision=expected_revision, before_save=lambda: self._admin(actor))

    async def migrate(self, actor, categories, timers):
        async with self.storage.command_lock:
            await self._admin(actor)
            return await self.storage.async_apply_migration(categories, timers,
                before_save=lambda: self._admin(actor))


def _feature(category):
    if category == 'bf_sessions':
        return 'feeding'
    if category not in ('feeding', 'lactation', 'diapers', 'sleep', 'growth'):
        raise ValueError('Unknown Baby category')
    return category


def _timer_feature(kind):
    if kind == 'bf':
        return 'feeding'
    if kind == 'sleep':
        return 'sleep'
    raise ValueError('Unknown Baby timer')


def _redact_result(result):
    """Only command receipts and record handles, never existing content."""
    if isinstance(result, bool):
        return result
    if isinstance(result, list):
        return [_redact_result(item) for item in result]
    if isinstance(result, dict):
        if 'category' in result and 'entry' in result:
            return {'category': result['category'], 'entry': _redact_result(result['entry']) if result['entry'] is not None else None,
                    **({'existing': True} if result.get('existing') else {})}
        if 'id' in result:
            return {'id': result['id'], 'redacted': True}
    return {'redacted': True}


def notify_update(hass, entry_id, category, *, operation='added'):
    """Publish state invalidation and an internal event only for saved entries."""
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from .const import EVENT_ENTRY_ADDED, signal_child_updated, signal_child_record_added
    async_dispatcher_send(hass, signal_child_updated(entry_id), category)
    if operation == 'added':
        async_dispatcher_send(hass, signal_child_record_added(entry_id), category)
    hass.bus.async_fire(EVENT_ENTRY_ADDED, {'entry_id': entry_id, 'category': category,
                                         'operation': operation})

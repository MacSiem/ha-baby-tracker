"""Config flow for HA Baby Tracker."""

from __future__ import annotations

import re
import unicodedata
from datetime import timezone
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from homeassistant.util import dt as dt_util

from .const import (
    CONF_DIAPER_REMINDER,
    CONF_FEEDING_REMINDER,
    CONF_NOTIFY_SERVICES,
    CONF_SHOW_PANEL,
    DEFAULT_SHOW_PANEL,
    DOMAIN,
)
from .notifications import async_send_test, available_notify_services
from .model import RETAINED_DAYS, retained_option_label
from .safe_store import StoreUnreadableError
from .retained import CONF_RESTORE_DIARY, async_list_retained

CONF_DATE_OF_BIRTH = "date_of_birth"
CONF_DIARY = "diary"
NEW_DIARY = "new"
CONF_SEND_TEST = "send_test"


class BabyTrackerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create one config entry per child."""

    VERSION = 1

    def __init__(self) -> None:
        self._retained: dict[str, dict[str, Any]] | None = None
        self._restore_id: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the user setup step."""
        errors: dict[str, str] = {}
        if self._retained is None:
            # A diary kept from a removed child can be restored (5.4.4).
            try:
                self._retained = await async_list_retained(self.hass)
            except StoreUnreadableError:
                self._retained = {}
                errors["base"] = "kept_diaries_unreadable"
            if self._retained:
                return await self.async_step_restore()
        restoring = self._retained.get(self._restore_id) if self._restore_id else None

        if user_input is not None:
            name = str(user_input.get(CONF_NAME, "")).strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            else:
                # Duplicate children are detected by their visible name. The
                # unique_id is opaque so non-Latin names never collide or
                # shrink (existing entries keep their original unique_id).
                if self._name_taken(name):
                    return self.async_abort(
                        reason="name_exists", description_placeholders={"name": name}
                    )
                await self.async_set_unique_id(uuid4().hex)
                data = {
                    CONF_NAME: name,
                    CONF_DATE_OF_BIRTH: user_input.get(CONF_DATE_OF_BIRTH),
                }
                if restoring is not None:
                    data[CONF_RESTORE_DIARY] = self._restore_id
                return self.async_create_entry(
                    title=name,
                    options={CONF_SHOW_PANEL: True},
                    data=data,
                )

        name_key = (vol.Required(CONF_NAME, default=restoring["name"]) if restoring
                    else vol.Required(CONF_NAME))
        dob = restoring.get("date_of_birth") if restoring else None
        dob_key = (vol.Optional(CONF_DATE_OF_BIRTH, description={"suggested_value": dob})
                   if dob else vol.Optional(CONF_DATE_OF_BIRTH))
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    name_key: selector.TextSelector(),
                    dob_key: selector.DateSelector(),
                }
            ),
            errors=errors,
            description_placeholders={"days": str(RETAINED_DAYS)},
        )

    async def async_step_restore(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Restore a diary kept from a removed child, or start a new empty one."""
        retained = self._retained or {}
        if user_input is not None:
            choice = user_input.get(CONF_DIARY)
            self._restore_id = choice if choice in retained else None
            return await self.async_step_user()
        try:
            tz = dt_util.get_time_zone(self.hass.config.time_zone) or timezone.utc
        except Exception:  # noqa: BLE001 - only the label's date
            tz = timezone.utc
        options = [
            selector.SelectOptionDict(value=diary_id, label=retained_option_label(item, tz=tz))
            for diary_id, item in retained.items()
        ]
        options.append(selector.SelectOptionDict(
            value=NEW_DIARY,
            label="New empty diary"))  # shown in the user's language via translation_key
        return self.async_show_form(
            step_id="restore",
            data_schema=vol.Schema({
                vol.Required(CONF_DIARY, default=options[0]["value"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST,
                                                  translation_key="restore_diary")),
            }),
            description_placeholders={"days": str(RETAINED_DAYS)},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Rename a child or correct the date of birth; entity IDs stay stable."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_NAME, "")).strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            elif self._name_taken(name, exclude_entry_id=entry.entry_id):
                errors[CONF_NAME] = "name_exists"
            else:
                # The entry's update listener reloads it once after this
                # update, so no second reload is scheduled here
                # (async_update_reload_and_abort would, and HA 2026.12 logs a
                # warning for it). async_update_and_abort is missing in
                # HA 2025.2, hence the explicit update + abort.
                self.hass.config_entries.async_update_entry(
                    entry,
                    title=name,
                    data={
                        **entry.data,
                        CONF_NAME: name,
                        CONF_DATE_OF_BIRTH: user_input.get(CONF_DATE_OF_BIRTH) or None,
                    },
                )
                return self.async_abort(reason="reconfigure_successful")
        current_dob = entry.data.get(CONF_DATE_OF_BIRTH)
        dob_key = (
            vol.Optional(CONF_DATE_OF_BIRTH, description={"suggested_value": current_dob})
            if current_dob else vol.Optional(CONF_DATE_OF_BIRTH)
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=entry.title): selector.TextSelector(),
                    dob_key: selector.DateSelector(),
                }
            ),
            errors=errors,
            description_placeholders={"name": entry.title},
        )

    def _name_taken(self, name: str, *, exclude_entry_id: str | None = None) -> bool:
        wanted = _name_key(name)
        return any(
            _name_key(entry.title) == wanted
            for entry in self._async_current_entries(include_ignore=False)
            if entry.entry_id != exclude_entry_id
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Expose the optional policy-filtered sidebar panel."""
        return BabyTrackerOptionsFlow()


class BabyTrackerOptionsFlow(OptionsFlow):
    """Options shared by this child's configuration entry (administrators only)."""

    def __init__(self) -> None:
        self._pending: dict[str, Any] | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        options = self.config_entry.options
        if user_input is not None:
            data = {
                CONF_SHOW_PANEL: bool(user_input.get(CONF_SHOW_PANEL)),
                CONF_FEEDING_REMINDER: _hours(user_input.get(CONF_FEEDING_REMINDER)),
                CONF_DIAPER_REMINDER: _hours(user_input.get(CONF_DIAPER_REMINDER)),
                CONF_NOTIFY_SERVICES: [str(item) for item in user_input.get(CONF_NOTIFY_SERVICES) or []],
            }
            if user_input.get(CONF_SEND_TEST):
                self._pending = data
                delivered = await async_send_test(self.hass, self.config_entry, data)
                missing = [name for name in data[CONF_NOTIFY_SERVICES]
                           if f"notify.{name}" not in delivered]
                return self.async_show_form(
                    step_id="test_sent",
                    data_schema=vol.Schema({}),
                    description_placeholders={
                        "sent": ", ".join(delivered),
                        "missing": ", ".join(f"notify.{name}" for name in missing) or "—",
                    },
                )
            return self.async_create_entry(data=data)

        available = available_notify_services(self.hass)
        chosen = [name for name in options.get(CONF_NOTIFY_SERVICES) or [] if isinstance(name, str)]
        # A chosen phone that no longer exists stays listed, so the form opens.
        services = sorted(set(available) | set(chosen))
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SHOW_PANEL,
                        default=options.get(CONF_SHOW_PANEL, DEFAULT_SHOW_PANEL),
                    ): bool,
                    vol.Required(
                        CONF_FEEDING_REMINDER, default=_hours(options.get(CONF_FEEDING_REMINDER))
                    ): _HOURS_SELECTOR,
                    vol.Required(
                        CONF_DIAPER_REMINDER, default=_hours(options.get(CONF_DIAPER_REMINDER))
                    ): _HOURS_SELECTOR,
                    vol.Optional(CONF_NOTIFY_SERVICES, default=chosen): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[selector.SelectOptionDict(
                                value=name,
                                label=f"notify.{name}" if name in available else f"notify.{name} (?)")
                                for name in services],
                            multiple=True,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Optional(CONF_SEND_TEST, default=False): bool,
                }
            ),
        )

    async def async_step_test_sent(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """The test went out; saving keeps the settings that were tested."""
        return self.async_create_entry(data=self._pending or dict(self.config_entry.options))


_HOURS_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0, max=24, step=0.5, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="h"
    )
)


def _hours(value: Any) -> float:
    """Reminder hours: 0 (off) to 24."""
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return min(24.0, number) if number > 0 else 0.0


def _name_key(value: str) -> str:
    """Compare child names case-insensitively in any script."""
    normalized = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", " ", normalized).strip().casefold()

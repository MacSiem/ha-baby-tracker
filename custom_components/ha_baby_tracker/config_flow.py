"""Config flow for HA Baby Tracker."""

from __future__ import annotations

import re
import unicodedata
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_SHOW_PANEL, DEFAULT_SHOW_PANEL, DOMAIN

CONF_DATE_OF_BIRTH = "date_of_birth"


class BabyTrackerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create one config entry per child."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the user setup step."""
        errors: dict[str, str] = {}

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
                return self.async_create_entry(
                    title=name,
                    options={CONF_SHOW_PANEL: True},
                    data={
                        CONF_NAME: name,
                        CONF_DATE_OF_BIRTH: user_input.get(CONF_DATE_OF_BIRTH),
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME): selector.TextSelector(),
                    vol.Optional(CONF_DATE_OF_BIRTH): selector.DateSelector(),
                }
            ),
            errors=errors,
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
    """Options shared by this child's configuration entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SHOW_PANEL,
                        default=self.config_entry.options.get(
                            CONF_SHOW_PANEL, DEFAULT_SHOW_PANEL
                        ),
                    ): bool,
                }
            ),
        )


def _name_key(value: str) -> str:
    """Compare child names case-insensitively in any script."""
    normalized = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", " ", normalized).strip().casefold()

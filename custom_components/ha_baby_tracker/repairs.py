"""Repairs fix flows for Baby Tracker (5.4.4): delete a kept diary now."""
from __future__ import annotations

from typing import Any

from homeassistant import data_entry_flow
from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .retained import ISSUE_PREFIX, async_discard_retained


class RetainedDiaryFixFlow(RepairsFlow):
    """Confirm, then delete the kept copy of a removed child's diary."""

    def __init__(self, diary_id: str) -> None:
        self._diary_id = diary_id

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> data_entry_flow.FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> data_entry_flow.FlowResult:
        if user_input is not None:
            await async_discard_retained(self.hass, self._diary_id)
            return self.async_create_entry(data={})
        issue = ir.async_get(self.hass).async_get_issue(DOMAIN, self.handler_issue_id)
        return self.async_show_form(
            step_id="confirm",
            description_placeholders=dict(issue.translation_placeholders or {}) if issue else None,
        )

    @property
    def handler_issue_id(self) -> str:
        return f"{ISSUE_PREFIX}{self._diary_id}"


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None) -> RepairsFlow:
    if issue_id.startswith(ISSUE_PREFIX):
        diary_id = str((data or {}).get("diary_id") or issue_id[len(ISSUE_PREFIX):])
        return RetainedDiaryFixFlow(diary_id)
    return ConfirmRepairFlow()

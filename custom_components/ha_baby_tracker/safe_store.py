"""A Store that says "no file" only when there is none.

Home Assistant lists ``.storage`` once, at its start, and answers ``None`` from
that list, so a file put back from a backup later looks missing. A file that is
not JSON is renamed to ``.corrupt.<time>`` and also answers ``None``. Taken as
"empty", either would let the next save write over the user's data or hide its
loss, so here both are errors, or the file is read.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

DAMAGED = "damaged"
UNREADABLE = "unreadable"


class StoreUnreadableError(ValueError):
    """The file exists (or existed) and its data is unknown; nothing may replace it."""

    def __init__(self, reason: str, what: str = "diary") -> None:
        super().__init__(f"The {what} file cannot be read ({reason}); nothing was changed")
        self.reason, self.what = reason, what


def _signature(path: str) -> tuple | None:
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


def _read_file(path: str, version: int) -> Any:
    data = json.loads(Path(path).read_bytes())
    if data == {}:
        return None
    if not isinstance(data, dict) or data.get("version") != version:
        raise ValueError("not a file of this version")
    return data["data"]


class SafeStore(Store):
    """Private, atomic Store for data that exists nowhere else."""

    def __init__(self, hass: HomeAssistant, version: int, key: str, *, what: str = "diary",
                 valid: Callable[[Any], bool] | None = None) -> None:
        super().__init__(hass, version, key, private=True, atomic_writes=True)
        self._what, self._valid = what, valid
        self._seen: tuple | None = None

    async def _stat(self) -> tuple | None:
        return await self.hass.async_add_executor_job(_signature, self.path)

    async def async_load(self) -> Any:
        try:
            seen = await self._stat()
            data = await super().async_load()
            if data is None and seen is not None and await self._stat() is not None:
                # The file is there, but not in the list made at the start.
                if invalidate := getattr(getattr(self, "_manager", None), "async_invalidate", None):
                    invalidate(self.key)
                    data = await super().async_load()
                if data is None and await self._stat() is not None:
                    data = await self.hass.async_add_executor_job(_read_file, self.path, self.version)
            if data is not None and self._valid is not None and not self._valid(data):
                raise ValueError("unexpected content")
        except Exception as err:  # noqa: BLE001 - no permission, disk error, newer version, other content
            raise StoreUnreadableError(UNREADABLE, self._what) from err
        if data is None and self._set_aside():
            raise StoreUnreadableError(DAMAGED, self._what)
        self._seen = seen
        return data

    def _set_aside(self) -> bool:
        """Home Assistant's own Repairs issue about this damaged file is still open."""
        prefix = f"storage_corruption_{self.key}_"
        return any(domain == "homeassistant" and issue_id.startswith(prefix)
                   and issue.active and issue.dismissed_version is None
                   for (domain, issue_id), issue in ir.async_get(self.hass).issues.items())

    @property
    def mark(self) -> list | None:
        """The file last loaded or saved, comparable after a restart."""
        return list(self._seen[:2]) if self._seen else None

    async def async_replaced(self) -> bool:
        """Whether someone put another file here since the last load or save."""
        now = await self._stat()
        return now is not None and now != self._seen

    async def async_save_confirmed(self, data: Any) -> None:
        """Save and read back; Home Assistant only logs some disk errors."""
        await self.async_save(data)
        # A fresh Store cannot return this instance's pending write buffer.
        fresh = SafeStore(self.hass, self.version, self.key, what=self._what)
        if await fresh.async_load() != data:
            raise ValueError("Storage save could not be confirmed")
        self._seen = fresh._seen

"""Constants for HA Baby Tracker."""

from __future__ import annotations

DOMAIN = "ha_baby_tracker"
NAME = "Baby Tracker"
VERSION = "5.4.5"
CARD_FILENAME = "ha-baby-tracker.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILENAME}"
STATIC_URL_BASE = f"/{DOMAIN}"
CARD_ELEMENT = "ha-baby-tracker"
PANEL_URL_PATH = "ha-baby-tracker"
PANEL_TITLE = "Baby Tracker"
PANEL_ICON = "mdi:baby-face-outline"
CONF_SHOW_PANEL = "show_panel"
DEFAULT_SHOW_PANEL = False

MANUFACTURER = "HA Tools"
MODEL = "Baby Tracker"

DATA_FRONTEND_REGISTERED = "frontend_registered"
DATA_PANEL_REGISTERED = "panel_registered"
DATA_PANEL_REQUESTERS = "panel_requesters"
DATA_SERVICES_REGISTERED = "services_registered"
DATA_STORES = "stores"
DATA_WS_REGISTERED = "ws_registered"

EVENT_ENTRY_ADDED = f"{DOMAIN}_entry_added"
# Internal: a child was loaded, disabled or removed. Not an event, so automations
# that listen for records do not run.
SIGNAL_CHILDREN_CHANGED = f"{DOMAIN}_children_changed"

SERVICE_LOG_FEEDING = "log_feeding"
SERVICE_LOG_DIAPER = "log_diaper"
SERVICE_LOG_SLEEP = "log_sleep"
SERVICE_LOG_GROWTH = "log_growth"
SERVICE_START_TIMER = "start_timer"
SERVICE_STOP_TIMER = "stop_timer"
SERVICE_UNDO_LAST = "undo_last"

STORAGE_VERSION = 1


def signal_child_updated(entry_id: str) -> str:
    """Return the dispatcher signal for one child entry."""
    return f"{DOMAIN}_{entry_id}_updated"


def signal_child_record_added(entry_id: str) -> str:
    """Internal post-commit notification; public bus invalidations cannot forge it."""
    return f"{DOMAIN}_{entry_id}_record_added"

# Optional reminders (5.4.4), per child in Options. 0 hours = off (default).
CONF_FEEDING_REMINDER = "feeding_reminder_hours"
CONF_DIAPER_REMINDER = "diaper_reminder_hours"
CONF_NOTIFY_SERVICES = "notify_services"
DATA_REMINDERS = "reminders"
# Children whose diary or access file cannot be read: {entry_id: (reason, what)}.
DATA_UNREADABLE = "unreadable"

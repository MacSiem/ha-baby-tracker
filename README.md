# Baby Tracker

![Baby Tracker — feeding, sleep and diapers](banner.png)


<!-- marketing-gallery -->
<p align="center">
  <a href="docs/screenshots/marketing/showcase-01.jpg"><img src="docs/screenshots/marketing/showcase-01-800.jpg" alt="Seven days of saved sleep and feeding times on one daily timeline" width="400"></a>
  <a href="docs/screenshots/marketing/showcase-02.jpg"><img src="docs/screenshots/marketing/showcase-02-800.jpg" alt="Weight and height charts over six months" width="400"></a><br>
  <a href="docs/screenshots/marketing/showcase-03.jpg"><img src="docs/screenshots/marketing/showcase-03-800.jpg" alt="Running sleep timer and today's sleep total" width="400"></a>
  <a href="docs/screenshots/marketing/showcase-04.jpg"><img src="docs/screenshots/marketing/showcase-04-800.jpg" alt="List of pumping and breastfeeding sessions with side and duration" width="400"></a>
</p>
<p align="center"><sub>Pictures are rendered from the card with sample data for a made-up child.</sub></p>
<!-- /marketing-gallery -->

Track feedings, lactation, diapers, sleep, and growth for each child in Home Assistant.

This is an independent, unofficial community integration. It is not affiliated
with or endorsed by the Home Assistant project, the Open Home Foundation, or
Nabu Casa. Home Assistant names and marks belong to their respective owners.

[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.2+-blue.svg?logo=homeassistant)](https://www.home-assistant.io/) [![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) [![Version](https://img.shields.io/github/v/release/MacSiem/ha-baby-tracker)](https://github.com/MacSiem/ha-baby-tracker/releases)

Part of the [HA Tools](https://github.com/MacSiem) ecosystem.

## How it works

**Install the integration, add a child, open Baby Tracker, and log an entry.**

1. **Server-side storage per child.** Each child is a config entry and device;
   entries (feeding, lactation, diapers, sleep, growth) are stored in Home
   Assistant's Store on the server — shared across browsers, subject to each child's access rules.
2. **The card is bundled.** The integration serves and registers the card JS
   automatically. A newly configured child enables the Baby Tracker sidebar
   panel for permitted users. Adding a dashboard card is optional.
3. **Sensors update automatically.** Logging an entry (from the card, a
   service call, or Assist) updates the per-child sensors, so automations can
   react to feedings, diapers and sleep.

Unfamiliar saved entry types or sides remain readable as their original labels, with a generic icon where needed. Viewing them does not rewrite saved records.

### Weekly summaries, growth and history

The current/previous week summary follows your HA first-weekday preference and
shows its actual date range from saved records.
Known amounts and durations are separated from missing values; linked feeding
and lactation pairs count once. Running timers are not counted as saved sleep.

Growth shows weight (kg) and height (cm) on separate interactive charts, using
the measurement date and real date spacing. Choose Chart or Data, filter the
period, and select points with touch or the keyboard. Missing values and dates
remain explicit; these are your logged measurements, without percentile curves.

History keeps active sleep and breastfeeding timers visible above the saved
records without counting them as completed entries. It includes all saved
categories, with local-day and type filters,
older/newest pagination and reset. Viewing history does not alter timers.
Configured children remain separate by their Home Assistant entry identity.

### Card views and household access

New cards start in **Compact**. Choose **Tile**, **Compact**, or **Full diary** in
the visual editor, together with the child, first tab, visible tabs, help,
support, and whether the main entry opens a diary window or the sidebar panel.
Existing configurations without a view stay Full; `compact: true` stays Compact.
Unavailable children remain explicitly unavailable instead of selecting another
child. Duplicate names have distinct labels.

Tile shows the latest feeding and a quick entry. Compact adds the latest diaper,
running sleep and saved-today totals. Quick entries save in one step: **Diaper**
offers Wet, Dirty or Both and saves at once, with **Undo** for 30 seconds;
**Sleep** starts or stops the sleep timer with one tap; **Feeding** starts the
left or right breastfeeding timer. **More…** opens the full diary with the
existing forms. Without the integration, quick entries open the diary as before.
The same household permissions apply. Running sleep is separate from saved sleep. History includes the same seven-day rhythm as a chart or table;
comparisons remain unavailable where the logs cannot establish comparable coverage.
Dates and times follow Home Assistant's locale, region, clock and time-zone
preferences. Calendar fields retain their original day; daily summaries use
the Home Assistant calendar, including daylight-saving changes.

Administrators can open **Config → Household access** for the selected child.
Visibility, reading and actions are independent. Choose household, administrator,
or named accounts, then explicitly save. Administrators do not bypass an
explicit account allowlist. Policy changes use a revision check; a conflict or
unconfirmed save requires a fresh read. Native Home Assistant resource permissions
still apply. Household users cannot manage children, migration or policy; in
**Config** they see these controls greyed out with the reason, and a category
they may read but not log shows a short note.

In Full, saving a form offers **Undo** for 30 seconds, which removes exactly the
records that were saved; **Close** hides the offer. A double tap on a save or Undo button sends one request.

In Full, administrators can choose the card view and **Add to dashboard**.
Choose an existing dashboard, view and grid section, review the inert preview,
then explicitly Add. No automatic dashboard save occurs. Undo restores the exact
previous configuration while the dialog remains open and the dashboard is
unchanged. A lost response is checked with a read, without replaying Add. Foreign
changes block Add or Undo. Home Assistant does not offer an atomic compare-and-save
for Lovelace: another editor can still change it between the final read and save.
YAML, strategy views and occupied Panel views remain read-only in this dialog.

### Reviewed JSON export

Open Export, choose a filename and review the exact file before Save. With the
current integration, only children and categories allowed by the separate
export and read permissions are included. Each child is read as one guarded
server snapshot; running timers follow the same read permissions. Revoked
access or a failed read prevents download. Older integrations without capability
facts retain the reviewed legacy export, including readable browser measurements;
unreadable legacy entries are explicitly omitted and left unchanged locally.

Names and dates of birth start off and can be included for this export only.
Notes, arbitrary text, HA/device/record identifiers and raw configuration are
excluded. Measurements and dates remain sensitive even when names use aliases.
This is a reviewed field export, not a byte-for-byte Store backup. Opening or
refreshing the preview does not save records or change timers. When Chrome only
starts a download, the dialog reports an unconfirmed save; inspect the file
before starting another export.

### What is automatic vs. manual

| Automatic | Manual |
|---|---|
| Card JS registration: one card source, no resource to edit | Creating one config entry per child |
| Per-child sensors from logged entries | Logging entries (card / service / Assist) |
| Sleep & breastfeeding timers state | Starting/stopping timers |
| Migration prompt from v4 localStorage | Confirming the migration |
| Reminder notifications once turned on; removed by the next record | Turning reminders on per child (Options, off by default) |
| Keeping a removed child's diary for 30 days | Choosing to restore it when adding the child again |

## Screenshots

The card with sample data for a made-up child, rendered from the bundled card file
outside Home Assistant.

**Tile**, **Compact** and **Full diary** views (the top of the Full diary is shown):

![Tile, Compact and Full diary views, light theme in English](docs/screenshots/card-variants-light.png)

![Tile, Compact and Full diary views, dark theme in Polish](docs/screenshots/card-variants-dark.png)

**Daily rhythm** in History: saved sleep and feeding times for seven days.

![Seven-day rhythm of sleep and feeding aligned with the hour axis](docs/screenshots/card-rhythm-light.png)

## What changed in v5

Baby Tracker is now a Home Assistant integration with server-side storage. The Lovelace card is still bundled, but it is served by the integration and automatically registered as a frontend resource.

Legacy no-backend mode is preserved: if the integration is not configured, the card continues to use browser localStorage.

## Installation

**New installation.** In HACS, download **Baby Tracker** (listed as an
**Integration**), restart Home Assistant and add a child in Settings → Devices &
services. If Baby Tracker is not listed in your HACS yet, add it as a custom
repository:

### HACS custom repository

1. Open HACS → ⋮ (top right) → **Custom repositories**.
2. Add `https://github.com/MacSiem/ha-baby-tracker` with category `Integration`.
3. Install **Baby Tracker**.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration → Baby Tracker**.
6. Create one integration entry per child. The child name is required; date of birth is optional.
   Two children cannot share the same name (letters in any script are fine, case is ignored).
   To rename a child or correct the date of birth later, choose **Reconfigure** on the entry;
   entity IDs stay the same.

Each child becomes a separate Home Assistant config entry and device.
When the integration is connected, use **Manage children in Home Assistant**
to add, rename or remove configured children. The browser-only child editor
is available only in legacy mode.
A newly created child enables the sidebar panel automatically. Existing entries
keep their panel setting, including an explicit disabled setting. You can change
**Show sidebar panel** in an entry's **Configure** options. The panel stays
registered while at least one entry requests it. Its generic sidebar link can
be visible to household accounts, but only children whose **Sidebar panel**
permission allows that account appear inside. A denied account sees an empty
access message. The panel configuration contains no child names or birth dates.
An existing panel at the same URL is preserved.

### Lovelace card

After the integration is loaded, the card JS is registered automatically. Add the card manually:

If this browser tab was already open when you added the first child, reload the page once before opening the card. Home Assistant may still have the earlier resource list in memory. No manual resource URL is needed.

```yaml
type: custom:ha-baby-tracker
```

In storage-mode dashboards, all children share one resource for the card. The
integration changes only resources at three exact paths: its own
(`/ha_baby_tracker/ha-baby-tracker.js`),
`/hacsfiles/ha-baby-tracker/ha-baby-tracker.js` and
`/local/community/ha-baby-tracker/ha-baby-tracker.js`; it keeps exactly one of
them, switched in place with the same resource ID. A copy at any other path (for
example a manual `/local/ha-baby-tracker.js`) belongs to you and is left
unchanged; while it is listed, the integration adds nothing next to it. A
resource the integration created itself carries a creation receipt and is
removed when the last child is unloaded, unless you have edited it. YAML
resources are never edited: the integration adds the card as a frontend module
only when your resources do not list a copy that can load. No manual resource
entry is required.

### Nothing to do when you update

- **Installed earlier from HACS as a Dashboard (card only, v4)?** Nothing
  changes. That entry keeps working, keeps getting updates in HACS and the card
  keeps your records in this browser, as before. Administrators also see a
  short note, which can be closed, and one Home Assistant notification about
  [moving to the integration](#move-to-the-integration).
- **Want the integration's extras** (records stored in Home Assistant and shared
  by every browser, per-child sensors, actions, the event and the sidebar
  panel)? See [Move to the integration](#move-to-the-integration). When both are installed, the card loads from exactly one of
  them – the newer copy, and the integration's copy when both have the same
  version – and switches by itself when either is updated or removed. You do
  not edit resources, there is no repair to confirm, and your cards and their
  settings stay as they are. Records kept in the browser can then be moved into
  the integration with **Migrate local data** (see
  [Migration from v4 localStorage](#migration-from-v4-localstorage)).
- **A card and an integration of different versions** work together; the card
  shows no warning and asks for no reload.
- **YAML-managed resources** are never edited. The integration adds the card as a
  frontend module only when your resources do not list a copy that can load. To
  list the integration's copy yourself, use
  `/ha_baby_tracker/ha-baby-tracker.js?v=5.4.3` with `type: module`.
- Disabling or removing the last child hands the card back to the Dashboard
  entry, if it is still installed.
- The Repairs notice about an old card copy from 5.4.0–5.4.1 disappears after
  the update.

### Move to the integration

Further development and support continue in the integration; the card on its
own gets fixes only. Only the integration provides:

- records stored in Home Assistant and shared by all devices, browsers and
  household members (on its own the card keeps them in one browser's local
  storage);
- sleep and breastfeeding timers kept by Home Assistant and visible on every
  device;
- per-child sensors, buttons, the sleep timer switch and the
  `ha_baby_tracker_entry_added` event, for automations and Assist;
- [actions](#actions-services) for automations, such as `log_feeding`,
  `log_diaper`, `log_sleep`, `log_growth`, `start_timer`, `stop_timer` and
  `undo_last`;
- the sidebar panel and **Add to dashboard**;
- household access rules for each child.

HACS keeps an installed entry in its category, so the Dashboard entry cannot
download the integration itself:

1. In HACS, open Baby Tracker and remove the **Dashboard** entry. Your records
   stay in the browser.
2. Restart Home Assistant. HACS (or Marketplace) now lists Baby Tracker as an
   **Integration**; download it there.
3. Restart Home Assistant again and add **Baby Tracker** in Settings → Devices &
   services → Add integration, once per child. Use the same child names as in
   the card.
4. Reload the browser.

You do not copy files or edit resources: the integration adds the card to your
dashboards by itself, and your cards keep their settings. Between steps 1 and 3
the cards show an error ("Custom element doesn't exist").

**Records kept in the browser** are not moved by themselves. Open the card as an
administrator in the browser that holds them: it shows a preview of what will be
moved and asks you to confirm (later: Config → **Migrate local data**). Children
are matched by exact, unique name. Migrate before logging new records in the
integration: a category that already has records for a child is skipped. The
browser copy is kept. See
[Migration from v4 localStorage](#migration-from-v4-localstorage).

### Przy aktualizacji nic nie trzeba robić

- **Instalacja z HACS jako Dashboard (sama karta, v4)?** Nic się nie zmienia.
  Ten wpis działa dalej, jak dotąd dostaje aktualizacje w HACS, a karta trzyma
  wpisy w tej przeglądarce. Administrator widzi też krótką, zamykaną informację
  i jedno powiadomienie Home Assistant o
  [przejściu na integrację](#przejście-na-integrację).
- **Dodatkowe funkcje integracji** (wpisy w Home Assistant wspólne dla
  wszystkich przeglądarek, czujniki dla każdego dziecka, akcje, zdarzenie i panel
  boczny): zobacz [Przejście na integrację](#przejście-na-integrację). Gdy
  zainstalowane są obie, karta ładuje się z dokładnie jednej – nowszej kopii, a
  przy tej samej wersji z kopii integracji – i przełącza się sama, gdy którąś
  zaktualizujesz albo usuniesz. Nie edytujesz zasobów, nie ma naprawy do
  zatwierdzenia, a karty i ich ustawienia zostają bez zmian. Wpisy z
  przeglądarki przeniesiesz potem do integracji przyciskiem **Przenieś lokalne
  dane**.
- **Karta i integracja w różnych wersjach** działają razem; karta nie pokazuje
  ostrzeżenia i nie prosi o odświeżenie.
- **Zasoby zarządzane w YAML** nie są edytowane. Integracja dodaje kartę jako
  moduł frontendu tylko wtedy, gdy zasoby nie wskazują działającej kopii. Kopię
  integracji możesz wpisać sam: `/ha_baby_tracker/ha-baby-tracker.js?v=5.4.3` z
  `type: module`.
- Wyłączenie albo usunięcie ostatniego dziecka oddaje kartę wpisowi Dashboard,
  jeśli jest zainstalowany.
- Komunikat w Ustawienia → System → Problemy o starej kopii karty z wersji 5.4.0–5.4.1 znika po
  aktualizacji.

### Przejście na integrację

Dalszy rozwój i wsparcie są w integracji; sama karta dostaje tylko poprawki.
Tylko integracja daje:

- wpisy zapisane w Home Assistant, wspólne dla wszystkich urządzeń, przeglądarek
  i domowników (sama karta trzyma je w pamięci jednej przeglądarki);
- timery snu i karmienia piersią prowadzone przez Home Assistant, widoczne na
  każdym urządzeniu;
- czujniki, przyciski, przełącznik timera snu i zdarzenie
  `ha_baby_tracker_entry_added` dla każdego dziecka, do automatyzacji i Assist;
- [akcje](#actions-services) do automatyzacji, np. `log_feeding`, `log_diaper`,
  `log_sleep`, `log_growth`, `start_timer`, `stop_timer` i `undo_last`;
- panel boczny i **Dodaj do pulpitu**;
- zasady dostępu domowników dla każdego dziecka.

HACS zostawia zainstalowany wpis w jego kategorii, więc wpis Dashboard nie
pobierze integracji:

1. W HACS otwórz Baby Tracker i usuń wpis **Dashboard**. Wpisy zostają w
   przeglądarce.
2. Uruchom Home Assistant ponownie. HACS (lub Marketplace) pokazuje teraz Baby
   Tracker jako **Integration**; pobierz go tam.
3. Uruchom Home Assistant ponownie i dodaj **Baby Tracker** w Ustawienia →
   Urządzenia oraz usługi → Dodaj integrację, raz dla każdego dziecka. Użyj tych
   samych imion co w karcie.
4. Odśwież przeglądarkę.

Nie kopiujesz plików i nie edytujesz zasobów: integracja sama dodaje kartę do
pulpitów, a karty zachowują ustawienia. Między krokami 1 i 3 karty pokazują
błąd („Custom element doesn't exist”).

**Wpisy z przeglądarki** nie przenoszą się same. Otwórz kartę jako administrator
w przeglądarce, w której są zapisane: karta pokaże podgląd tego, co zostanie
przeniesione, i poprosi o potwierdzenie (później: Ustawienia → **Przenieś
lokalne dane**). Dzieci są dopasowywane po dokładnym, jednoznacznym imieniu.
Przenieś wpisy, zanim zaczniesz zapisywać nowe w integracji: kategoria, która ma
już wpisy dziecka, jest pomijana. Kopia w przeglądarce zostaje.

## Entities

Each child is a device. Entity names are shown in English or Polish according
to your Home Assistant language.

Home Assistant creates the entity IDs when the child is added, from the child's
name and the entity name in the Home Assistant language at that time (for some
languages it uses English). The IDs below are for a child named **Baby 1** on
an English Home Assistant; on a Polish one the same sensor is, for example,
`sensor.baby_1_od_ostatniego_karmienia` instead of
`sensor.baby_1_since_last_feeding`. Changing the language later does not
change existing IDs, and you can rename them yourself. To find the real IDs,
open **Settings → Devices & services → Baby Tracker**, select the child's
device, or search **Settings → Devices & services → Entities** for the child's name.

| Entity (example ID, English Home Assistant) | Type | What it shows |
|---|---|---|
| `sensor.baby_1_last_feeding` | timestamp | Time of the newest saved feeding (bottle, solid, breast, breastfeed lactation records and finished breastfeeding sessions) |
| `sensor.baby_1_since_last_feeding` | duration (min) | Minutes since the newest saved feeding, shown as whole minutes; updates every minute. `unknown` until a feeding is saved |
| `sensor.baby_1_feedings_today` | measurement (feedings) | Feedings saved for the current Home Assistant day |
| `sensor.baby_1_last_diaper` | timestamp | Time of the newest saved diaper change |
| `sensor.baby_1_diapers_today` | measurement (diapers) | Diapers saved for the current Home Assistant day |
| `sensor.baby_1_sleep_today` | duration (h) | Saved sleep for the current Home Assistant day, split at midnight; a running timer is not counted. `unknown` when a saved sleep has no duration |
| `binary_sensor.baby_1_sleeping` | binary sensor | On while the sleep timer is running |
| `switch.baby_1_sleep_timer` | switch | Starts and stops the same sleep timer as the card |
| `button.baby_1_wet_diaper` | button | Saves a wet diaper now |
| `button.baby_1_dirty_diaper` | button | Saves a dirty diaper now |
| `event.baby_1_entry` | event | Fires with event type `feeding`, `diaper` or `sleep` after such a record is saved |

Sensors are computed from the integration Store on startup; they do not depend on `RestoreEntity`.

Why a sensor shows **Unknown** (Nieznany): the last/since sensors have no saved record of that kind yet (save one and they update at once), "Sleep today" has a saved sleep without a duration, or the child is disabled in **Settings → Devices & services** (enable it again). The card explains the same cases in words: "No record" with a hint to add the first one, "Hidden" when the child's access rules hide a category (ask an administrator), "Unconfirmed" when saved records could not be read (check the connection; the card tries again) and how to add or enable a child when none is available.

A record saved on a device whose clock runs more than five minutes ahead of Home Assistant is a future record: the "last" sensors, "since last feeding", the reminders and the Tile/Compact cards skip it until its time comes, then count it.

## Reminders

Optional and **off by default**, so nothing changes until you turn them on. Per child, an administrator opens **Settings → Devices & services → Baby Tracker → (child) → Configure** (Przypomnienia w Opcjach):

- **Remind when this many hours have passed since the last feeding** (Przypomnij, gdy od ostatniego karmienia minie X h) and the same for the **last diaper change**. `0` = off.
- **Also send to these phones or notify services**: optional, chosen from your existing `notify.*` services (for example `notify.mobile_app_…`). A service that no longer exists is skipped and noted in the log.
- **Send a test notification now**: sends a test to Home Assistant notifications and the chosen services and shows where it went; then save.

How it behaves:

- One Home Assistant notification per child and kind (feeding, diaper) once the time has passed. It is replaced, never stacked; phones from the Companion app also replace their previous reminder.
- It goes away by itself as soon as a new feeding (or diaper) is saved, from the card, an action, a button or an automation.
- It is not repeated while the same period stays overdue, not even after a Home Assistant restart. The next reminder comes only after a new record starts a new period.
- Only administrators can change these settings (Home Assistant shows **Configure** to administrators only).

## Event

After every confirmed change the integration fires the Home Assistant event
`ha_baby_tracker_entry_added`. Its data never contains the record itself:

| Field | Values |
|---|---|
| `entry_id` | The child's config entry ID |
| `category` | `feeding`, `lactation`, `diapers`, `sleep`, `growth`, `bf_sessions` (breastfeeding sessions), `running_timers` or `access_policy` |
| `operation` | `added`, `updated`, `deleted`, `timer_started`, `migration` or `policy` |

Stopping a timer saves a record, so it fires `category: sleep` or
`category: bf_sessions` with `operation: added`. Starting a timer fires
`category: running_timers` with `operation: timer_started`. Saving a child's
access rules fires `category: access_policy` with `operation: policy`. Adding,
enabling, disabling, removing or reloading a child fires no event.

## Actions (services)

Every action can target a child by exact `child` name, by the child's config
`entry_id`, or by the child device (`device_id`, also as a device target).
`entry_id` is the config entry ID shown in the URL when you open the child's
entry in **Settings → Devices & services**; it is stable even if you rename the
child. If exactly one child is configured, all targeting fields can be omitted.

Actions use the same rules as the card. Called from the UI, they act as the
signed-in user and follow that child's access rules. Called from an automation
or script, they act for the household: they work when the feature uses the
default or *household* rule, and are refused when it is limited to
administrators or selected users. A refused call fails with "Unauthorized" and
saves nothing.

| Action | What it does | Returns data |
|---|---|---|
| `ha_baby_tracker.log_feeding` | Save a feeding | – |
| `ha_baby_tracker.log_diaper` | Save a diaper change | – |
| `ha_baby_tracker.log_sleep` | Start/stop the sleep timer or save a sleep interval | – |
| `ha_baby_tracker.log_growth` | Save weight, length and/or head circumference | optional |
| `ha_baby_tracker.start_timer` | Start the sleep or breastfeeding timer | – |
| `ha_baby_tracker.stop_timer` | Stop a running timer and save the record | optional |
| `ha_baby_tracker.undo_last` | Remove the most recent saved record | optional |

### Log feeding

```yaml
action: ha_baby_tracker.log_feeding
data:
  child: "Baby 1"
  type: bottle
  amount: "120 ml"
  time: "07:30"
  notes: "Morning bottle"
```

`type` can be `breast`, `bottle`, or `solid`. `time` accepts `HH:MM` or an ISO datetime and defaults to now. `HH:MM` is the clock of Home Assistant; an hour more than 5 minutes ahead means yesterday. The same goes for `start` and `end` of `log_sleep`.

An optional `side` field (`left`, `right`, or `both`) records which breast was
used — handy for `breast` feedings:

```yaml
action: ha_baby_tracker.log_feeding
data:
  child: "Baby 1"
  type: breast
  side: left
```

### Log diaper

```yaml
action: ha_baby_tracker.log_diaper
data:
  child: "Baby 1"
  type: both
  notes: "After nap"
```

`type` can be `wet`, `dirty`, or `both`.

### Log sleep

Start and stop the timer:

```yaml
action: ha_baby_tracker.log_sleep
data:
  child: "Baby 1"
  action: start
```

```yaml
action: ha_baby_tracker.log_sleep
data:
  child: "Baby 1"
  action: stop
```

Or log an explicit interval:

```yaml
action: ha_baby_tracker.log_sleep
data:
  child: "Baby 1"
  start: "2026-06-12T20:00:00"
  end: "2026-06-12T21:15:00"
```

### Log growth

Saves the same records as the card's Growth tab: one record per measurement,
all in one save. Give at least one of `weight` (kg, up to 100), `length`
(cm, up to 250) or `head_circumference` (cm, up to 100); values must be above 0.
`date` is the measurement date (`YYYY-MM-DD`), defaults to today and cannot be
in the future.

```yaml
action: ha_baby_tracker.log_growth
data:
  child: "Baby 1"
  weight: 6.85
  length: 64.5
  head_circumference: 41.2
  date: "2026-12-04"
```

With a response variable the action returns the saved record IDs:

```yaml
entry_id: 01JEXAMPLECHILD
records:
  - category: growth
    record_id: 3f2c…
    type: weight
```

### Start and stop a timer

`timer` is `sleep` or `breastfeeding`. For the breastfeeding timer you can
choose `side` (`left` or `right`, default `left`). Starting a timer that is
already running keeps its original start time.

```yaml
action: ha_baby_tracker.start_timer
data:
  child: "Baby 1"
  timer: breastfeeding
  side: right
```

```yaml
action: ha_baby_tracker.stop_timer
data:
  child: "Baby 1"
  timer: breastfeeding
```

`stop_timer` saves a sleep record or a breastfeeding session, exactly like the
card, and fails with "This timer is not running" when nothing is running. Its
response contains `entry_id`, `category` (`sleep` or `bf_sessions`) and
`record_id`.

### Undo the last entry

`undo_last` removes the most recent record of the child that was saved since
Home Assistant started — from the card, an action, a diaper button or a timer.
A save of a linked pair (for example a breastfeed and its lactation record, or
several growth measurements logged together) is removed together. Records that
were already removed are skipped, so calling it again steps further back
(up to the last 20 saves). After a restart, or after the child entry is
reloaded, there is nothing to undo; remove older records in the diary.

Optionally limit it to one `category`: `feeding`, `bf_sessions`, `lactation`,
`diapers`, `sleep` or `growth`.

```yaml
action: ha_baby_tracker.undo_last
data:
  child: "Baby 1"
  category: diapers
```

The response lists what was removed:

```yaml
entry_id: 01JEXAMPLECHILD
removed:
  - category: diapers
    record_id: 9a1d…
```

When there is nothing to undo the action fails with "There is nothing to undo".
A running timer is not a record; stop it with `stop_timer` instead.

## Automation examples

The examples use the English entity IDs of a child named **Baby 1**. Before
you paste one, replace each `baby_1_…` entity ID with your own (see
[Entities](#entities)), or paste the YAML into the automation editor and pick
the entity in the visual editor. Actions find the child by `child` name, so
they need no entity ID.

Feeding reminder — notify when three hours have passed since the last saved
feeding:

```yaml
alias: Baby feeding reminder
triggers:
  - trigger: numeric_state
    entity_id: sensor.baby_1_since_last_feeding
    above: 180
actions:
  - action: notify.notify
    data:
      message: >-
        Last feeding was {{ (states('sensor.baby_1_since_last_feeding') | float(0) / 60) | round(1) }} h ago.
```

Sleep timer from a button — one press starts sleep, the next press stops it
and saves the sleep record (use your own button entity):

```yaml
alias: Baby sleep button
triggers:
  - trigger: state
    entity_id: input_button.baby_sleep
actions:
  - if:
      - condition: state
        entity_id: binary_sensor.baby_1_sleeping
        state: "on"
    then:
      - action: ha_baby_tracker.stop_timer
        data:
          child: "Baby 1"
          timer: sleep
    else:
      - action: ha_baby_tracker.start_timer
        data:
          child: "Baby 1"
          timer: sleep
```

The same toggle is also available without an automation as
`switch.baby_1_sleep_timer`.

Growth log from a smart scale (replace `sensor.baby_scale_weight` with your
scale's weight sensor in kg):

```yaml
alias: Baby weight from scale
triggers:
  - trigger: state
    entity_id: sensor.baby_scale_weight
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.state | float(0) > 0 }}"
actions:
  - action: ha_baby_tracker.log_growth
    data:
      child: "Baby 1"
      weight: "{{ trigger.to_state.state | float }}"
```

React to new records with the event — for example announce every saved diaper:

```yaml
alias: Diaper saved
triggers:
  - trigger: event
    event_type: ha_baby_tracker_entry_added
    event_data:
      category: diapers
      operation: added
actions:
  - action: notify.notify
    data:
      message: "Diaper saved."
```

Undo from a second button, and tell what was removed:

```yaml
alias: Baby undo button
triggers:
  - trigger: state
    entity_id: input_button.baby_undo
actions:
  - action: ha_baby_tracker.undo_last
    data:
      child: "Baby 1"
    response_variable: undo
    continue_on_error: true
  - action: notify.notify
    data:
      message: >-
        {{ 'Removed: ' ~ (undo.removed | map(attribute='category') | join(', ')) if undo is defined and undo.removed is defined else 'Nothing to undo.' }}
```

## Assist examples

You can wire custom sentences or Assist automations to the actions:

```yaml
intent_script:
  LogBabyBottle:
    action:
      - action: ha_baby_tracker.log_feeding
        data:
          child: "Baby 1"
          type: bottle
          amount: "{{ amount }} ml"
    speech:
      text: "Bottle logged."
```

```yaml
intent_script:
  LogBabyDiaper:
    action:
      - action: ha_baby_tracker.log_diaper
        data:
          child: "Baby 1"
          type: "{{ diaper_type }}"
    speech:
      text: "Diaper logged."
```

## Migration from v4 localStorage

When the v5 card detects the integration backend and finds old browser localStorage data, it previews the number of records and running timers before asking for confirmation. Matching uses exact, unique child names. If two local children share a name or two integration entries have the same title, those children are skipped and reported as ambiguous so their records cannot be merged into the wrong child. Unmatched data remains in browser storage.

The migration is idempotent: Store categories that already contain data are skipped instead of overwritten, including when new data arrives between preview and commit. Partial migrations remain retryable after the ambiguous names are resolved. The card does not delete the old localStorage records. After cancelling, an administrator can open the Config tab and choose **Migrate local data** to review a fresh preview and confirm again. Reopening the card does not automatically repeat a declined prompt, and a completed migration is not offered again.

Review and keep a JSON export before migrating if the data matters to you.
The export includes reviewed fields from all six categories and both running
timers. Child aliases keep separate Home Assistant entries distinct even when
names match; raw entry IDs never appear, including with private fields enabled.
`legacy_storage` contains reviewed projections of readable older records, not
original JSON strings. Notes and arbitrary text are excluded. Unreadable older
bytes stay local and are listed as omitted. A failed server read prevents Save.
This is not a raw Store backup or an automatic restore file.

## Storage and privacy

- Data is stored in Home Assistant's server-side Store per child config entry, including when children share a display name.
- The card clears a form only after the server confirms the save. On an error, keep the form open, check the connection and retry; server mode does not make an extra browser backup.
- Linked feeding/lactation records are saved together. A failed timer stop keeps the timer visible so it can be retried.
- Storage writes are atomic and the files use Home Assistant's private Store option. The integration reads the saved state back before reporting success.
- Per-child household access rules independently control feature visibility, reading and execution. Defaults allow household record access; administrators can restrict features to administrators or named active accounts. Explicit named-user rules also apply to administrators. Sidebar visibility is a separate feature and does not grant record or export access.
- Removing a child config entry keeps that child's diary for 30 days and then deletes it; see [Removing a child](#removing-a-child).
- Limit: each child keeps at most 10 000 records per category (feeding, lactation, diapers, sleep, growth, breastfeeding sessions). From 9 000 records in a category, **Settings → System → Repairs** shows a reminder to export. Above 10 000, the oldest records of that category are removed on the next save, so export regularly if you keep long histories. The card stays responsive up to this limit: it processes the records again only when they, the selected child, the time zone or the permissions change.
- With a Dashboard (HACS plugin) download and the integration installed together, the card loads from exactly one of them (the newer copy) without a repair or a banner; see [Nothing to do when you update](#nothing-to-do-when-you-update). A copy at another path (for example a v4 `ha-baby-tracker.js` under `/local`) is left to you.
- The bundled card still has localStorage fallback when the backend is absent. Users sharing the same browser profile and Home Assistant origin also share that local data.
- The integration does not send child records to an external service and uses no telemetry, analytics or CDN-hosted scripts. Its commands communicate with your Home Assistant instance.
- Reminders (off by default) put the child's name and the time of the last feeding or diaper into a Home Assistant notification and, only if you choose them, into the notify services you selected. Phones receive them the way your notify service delivers them (for example through the Companion app's push service).
- JSON export saves reviewed fields as plaintext to the location you choose in your browser. Protect that file as you would other household data. The optional support link opens an external website only when clicked and does not include child records.
- Home Assistant entities, automation consumers, logs and backups remain subject to your Home Assistant configuration and access permissions.
- Weekly summaries use the Home Assistant time zone and your HA first-weekday preference, showing the actual date range. Counts and totals come from saved records, never running timers. Sleep splits at local midnight and overlapping intervals count once; a wet-and-dirty diaper counts in both categories. Explicit linked feeding/lactation pairs count once; pumping is not child intake. Unknown diary coverage prevents a percentage comparison. Displayed clocks follow your HA local/server time-zone preference independently of day grouping.
- Recent journals sort saved event times (or the measurement date for growth), so importing an older record does not make it the newest event. They use the same HA display date/clock preferences as History. The Sleep tab shares the canonical midnight split and overlap union; missing duration keeps the full daily total unknown.
- Milk totals include explicit ml values and numeric bottle amounts; minutes, grams and unspecified breastfeed volumes are unknown. Missing milk volumes, sleep durations and dates are shown separately; “—” means no known total, not zero.
- Growth provides separate weight (kg) and height (cm) SVG charts with calendar date spacing, all/30/90/365-day periods and Chart/Data views using the same measurements. The date is the measurement date, not when it was entered. Missing values and undated measurements remain in Data; they are excluded from plotted points. Select a point by tapping its labelled button or using keyboard focus, Enter/Space and arrow/Home/End keys. Head circumference remains in the measurement journal.

### Removing a child

Removing a child (**Settings → Devices & services → Baby Tracker → ⋮ → Delete**) no longer destroys its diary at once. This helps when you remove and add the integration entry again, for example while troubleshooting.

- All records and the child's access rules are kept as a private copy in Home Assistant's storage, with the child's name, the number of records and the removal date. A child with no records leaves nothing to keep.
- When you add a child again, Baby Tracker asks whether to restore a kept diary, shown as name · records · date the child was removed (for example "Ola · 12 · 2026-12-16"), or to start a new empty diary. Restoring brings back every record; the child gets new entities that work like before (check automations that used the old entity IDs).
- Each kept diary is shown in **Settings → System → Repairs**, for example "Diary of Ola is kept until 2027-01-15". Select it to see how to restore it, or confirm to **delete it now**. The notice stays after a restart and goes away when the diary is restored, deleted or expires.
- A kept diary is deleted for good 30 days after the removal (checked whenever Baby Tracker starts). Export the data first if you need it longer.
- With no child left, Home Assistant does not load Baby Tracker after a restart. You can still confirm the notice in Repairs then; the diary itself is deleted the next time Baby Tracker starts (when you add a child), and expired diaries are also deleted then. A restore chosen while adding that child wins over an earlier confirmation.
- Exceptions: if Home Assistant restarts within about 15 seconds after you remove the last child, or does not save its Repairs notices within about 8 minutes, confirming the notice may not delete the diary. It is then kept and offered again when you add a child; delete it from Repairs at that point. Also, if you add a child within about 10 seconds after confirming the notice (about 3 minutes if you confirm while Home Assistant is still starting), Home Assistant may not have saved the confirmation yet. The diary is then kept and offered when you add the child, and its notice comes back: confirm it again to delete the diary.
- If you put a kept diary back by hand, restore only the file `.storage/ha_baby_tracker.retained`, not `ha_baby_tracker.retained_mark`.
- Do not delete `.storage/repairs.issue_registry`, and do not restore only that file from an older copy, while a diary is kept: a notice missing from that file can count as confirmed, and the diary may then be deleted the next time Baby Tracker starts.
- Removing the last child still removes the card resource and the sidebar panel the integration created, as before.

**Usuwanie dziecka.** Usunięcie dziecka nie kasuje od razu jego dziennika. Wszystkie wpisy i zasady dostępu są przechowywane przez 30 dni. Gdy ponownie dodasz dziecko, Baby Tracker zapyta, czy przywrócić zachowany dziennik (opisany jako imię · liczba wpisów · data usunięcia, np. „Ola · 12 · 2026-12-16”), czy zacząć nowy, pusty. Każdy zachowany dziennik widać w **Ustawienia → System → Problemy** (np. „Ola: dziennik do 2027-01-15”); po wybraniu go zobaczysz, jak go przywrócić, i możesz potwierdzić, aby **usunąć go od razu**. Po 30 dniach zachowana kopia jest usuwana na stałe, więc jeśli potrzebujesz danych dłużej, najpierw je wyeksportuj. Gdy nie ma już żadnego dziecka, po ponownym uruchomieniu Home Assistant nie wczytuje Baby Tracker: potwierdzenie w Problemach zadziała, ale sam dziennik zostanie usunięty dopiero przy następnym uruchomieniu Baby Tracker (po dodaniu dziecka). Jeśli przy dodawaniu tego dziecka wybierzesz przywrócenie, ten wybór ma pierwszeństwo przed wcześniejszym potwierdzeniem. Wyjątki: gdy Home Assistant uruchomi się ponownie w ciągu około 15 sekund od usunięcia ostatniego dziecka albo przez około 8 minut nie zapisze powiadomień w Problemach, potwierdzenie może nie usunąć dziennika. Zostaje wtedy zachowany i pojawi się przy dodawaniu dziecka; usuń go wówczas w Problemach. Podobnie, jeśli dodasz dziecko w ciągu około 10 sekund od potwierdzenia (około 3 minut, jeśli potwierdzisz, gdy Home Assistant jeszcze się uruchamia), Home Assistant może nie mieć jeszcze zapisanego potwierdzenia. Dziennik zostaje wtedy zachowany i pojawi się przy dodawaniu dziecka, a powiadomienie wróci: potwierdź je ponownie, aby usunąć dziennik. Przy ręcznym przywracaniu zachowanego dziennika przywracaj tylko plik `.storage/ha_baby_tracker.retained`, bez `ha_baby_tracker.retained_mark`. Dopóki jakiś dziennik jest zachowany, nie usuwaj pliku `.storage/repairs.issue_registry` i nie przywracaj samego tego pliku ze starszej kopii: brak powiadomienia w tym pliku może zostać uznany za potwierdzenie, a dziennik usunięty przy następnym uruchomieniu Baby Tracker.

### When a save is not confirmed

A lost connection, a restart or a disk error can hide whether Home Assistant saved an entry. The card then says "Save was not confirmed", keeps what you typed and reads the diary again as soon as it can.

- **It was saved after all.** The record appears, the unchanged form is cleared and **Undo** is offered.
- **It was not saved.** Save again with the same button. The repeat carries the same record ID, so the entry is stored once even if the first save did arrive. On Compact and Tile cards this works for five minutes, in the full card for 15 minutes.
- **No answer.** After 30 seconds the card stops waiting and you can save again.
- **Home Assistant draws the dashboard again after the lost connection.** The new card shows the last message, with **Undo** when there is one, for up to 30 seconds after it first appeared. In the full card a failed save and a message that Undo removed only part of an entry, or nothing, stay until you save again or select **Close**. The message does not come back after you open another view.
- **You changed the form meanwhile.** Nothing in it is cleared or changed. If the first entry was saved, the form says "The previous entry was saved. Undo it if you want to save the corrected one." with **Undo** for that entry. The notice stays until you save the form, undo the entry or select **Close**. Without Undo the corrected form is saved as a second entry.
- **You changed the child or left the view.** What you typed stays for up to 15 minutes, until the page is reloaded.
- **Somebody else changed the entry meanwhile.** The card says "Not saved: the entry was changed in the meantime. The next save will add a new one." and keeps your form.
- **Undo was not confirmed.** **Undo** stays until the next save or until you select **Close**, and you can select it again (on Compact and Tile cards for 30 seconds). For a feeding with its lactation record it removes both, also when only one was removed before. An entry that was changed since, for example with `update_entry`, is not removed once the card has read the change; if the other half is already gone, the card says so.

For your own WebSocket calls: `add_entry` and `add_entries` accept an `id` in the entry. The same `id` with the same content returns the saved record (`add_entries` marks it `existing`) without a second record or event. The same `id` with other content is refused with `id_in_use`; change a record with `update_entry`. Without an `id` every call adds a new record, as before.

**Gdy zapis nie jest potwierdzony.** Utrata połączenia, ponowne uruchomienie lub błąd dysku mogą ukryć, czy Home Assistant zapisał wpis. Karta pokazuje wtedy „Nie potwierdzono zapisu”, zostawia wpisany tekst i czyta dziennik ponownie, gdy tylko może.

- **Wpis jednak się zapisał.** Pojawia się na liście, niezmieniony formularz się czyści i możesz wybrać **Cofnij**.
- **Wpis się nie zapisał.** Zapisz jeszcze raz tym samym przyciskiem. Powtórka ma ten sam identyfikator, więc wpis zapisze się raz, nawet jeśli pierwszy zapis dotarł. Na kartach Compact i Tile działa to przez pięć minut, w pełnej karcie przez 15 minut.
- **Brak odpowiedzi.** Po 30 sekundach karta przestaje czekać i możesz zapisać ponownie.
- **Home Assistant po utracie połączenia rysuje pulpit od nowa.** Nowa karta pokazuje ostatni komunikat, także z przyciskiem **Cofnij**, do 30 sekund od jego pierwszego pojawienia się. W pełnej karcie komunikat o nieudanym zapisie oraz o tym, że Cofnij usunęło tylko część wpisu albo nic, zostaje do następnego zapisu albo do wybrania **Zamknij**. Po przejściu na inny widok komunikat nie wraca.
- **Formularz został w tym czasie zmieniony.** Nic w nim nie znika ani się nie zmienia. Jeśli pierwszy wpis się zapisał, formularz pokazuje: „Poprzedni wpis został zapisany. Cofnij go, jeśli chcesz zapisać poprawiony.” z przyciskiem **Cofnij** dla tego wpisu. Komunikat zostaje, dopóki nie zapiszesz formularza, nie cofniesz wpisu albo nie wybierzesz **Zamknij**. Bez cofnięcia poprawiony formularz zapisze się jako drugi wpis.
- **Zmieniasz dziecko lub schodzisz z widoku.** Wpisane dane zostają do 15 minut, dopóki nie przeładujesz strony.
- **Ktoś inny zmienił w tym czasie wpis.** Karta pokazuje: „Nie zapisano: wpis zmieniono w międzyczasie. Kolejny zapis doda nowy.” i zostawia Twój formularz.
- **Cofnięcie nie zostało potwierdzone.** Przycisk **Cofnij** zostaje do następnego zapisu albo do wybrania **Zamknij** i możesz wybrać go ponownie (na kartach Compact i Tile przez 30 sekund). Przy karmieniu z wpisem laktacji usuwa oba wpisy, także gdy wcześniej usunął się tylko jeden. Wpis zmieniony w międzyczasie, na przykład przez `update_entry`, nie zostanie usunięty, jeśli karta odczytała już tę zmianę; gdy druga połowa jest już usunięta, karta o tym mówi.

### A diary file that cannot be read

Each child's diary is the file `.storage/ha_baby_tracker.<ID>` in the Home Assistant configuration folder, its access rules are in the same name with `.access`, and diaries kept after removing a child are in `ha_baby_tracker.retained`. When a child's file cannot be read, the card and **Settings → Devices & services → Baby Tracker** say so. The child stays unavailable and nothing is written over the file.

- **Damaged file.** Home Assistant renames it to `….corrupt.<time>` and shows a notice in **Settings → System → Repairs**. To get the diary back, put a copy from a backup in its place under the original name, then select **⋮ → Reload** at the child. To start with an empty diary instead, confirm the notice in Repairs and select **Reload**. The damaged file stays where it is.
- **No permission, disk error or a file from a newer version.** Correct the permissions, check the disk, or update Baby Tracker. Baby Tracker tries again by itself; **Reload** tries at once.
- **Putting back a copy from a backup** works while Home Assistant runs; no restart is needed. Baby Tracker reads a replaced file before the next save. A file that arrives while a save is under way makes that save fail. Only one that lands during the write itself (a fraction of a second) can still be overwritten; to rule that out, stop Home Assistant first. Records saved after that backup are not in it.
- **Unreadable access rules** (`.access`). If you remove such a child, its diary is kept for 30 days like any other. After you restore it, only administrators see it until an administrator saves new access rules.
- **Data this version does not know.** If a file holds unknown fields or access rules that are not valid, which the next save would drop, Baby Tracker first copies the file to `….before.<time>` next to it and writes the name of the copy to the log. There is one copy of one file, also when the save then fails and is repeated. The log never contains diary content.
- **Who sees the message.** Administrators, and household members whose access rules for that child can be read and allow them to see it. The child's name and the steps to repair the file are shown to administrators only; household members are asked to tell an administrator about a damaged file, and otherwise read that the card tries again.
- **Without access to the files** you can remove the child and add it again. An unreadable diary file stays on disk, and the new child starts with an empty diary.

**Nie można odczytać pliku dziennika.** Dziennik każdego dziecka to plik `.storage/ha_baby_tracker.<ID>` w folderze konfiguracji Home Assistant, zasady dostępu są w pliku o tej samej nazwie z końcówką `.access`, a dzienniki zachowane po usunięciu dziecka w `ha_baby_tracker.retained`. Gdy pliku dziecka nie da się odczytać, mówi o tym karta oraz **Ustawienia → Urządzenia oraz usługi → Baby Tracker**. Dziecko jest wtedy niedostępne, a plik nie jest nadpisywany.

- **Uszkodzony plik.** Home Assistant zmienia jego nazwę na `….corrupt.<czas>` i pokazuje komunikat w **Ustawienia → System → Problemy**. Aby odzyskać dziennik, wstaw w to miejsce kopię zapasową pod pierwotną nazwą i wybierz przy dziecku **⋮ → Wczytaj ponownie**. Aby zacząć pusty dziennik, potwierdź komunikat w Problemach i wybierz **Wczytaj ponownie**. Uszkodzony plik zostaje na dysku.
- **Brak uprawnień, błąd dysku lub plik z nowszej wersji.** Popraw uprawnienia, sprawdź dysk albo zaktualizuj Baby Tracker. Baby Tracker sam spróbuje ponownie; **Wczytaj ponownie** robi to od razu.
- **Kopię zapasową** możesz wstawić przy działającym Home Assistant, bez ponownego uruchamiania. Baby Tracker wczytuje podmieniony plik przed następnym zapisem. Plik wstawiony, gdy zapis już trwa, sprawia, że ten zapis się nie udaje. Nadpisany może zostać tylko plik wstawiony w samej chwili zapisywania na dysk (ułamek sekundy); aby to wykluczyć, najpierw zatrzymaj Home Assistant. W kopii nie ma wpisów zapisanych po jej utworzeniu.
- **Nieczytelne zasady dostępu** (`.access`). Gdy usuniesz takie dziecko, jego dziennik jest przechowywany przez 30 dni jak każdy inny. Po przywróceniu widzą go tylko administratorzy, dopóki administrator nie zapisze nowych zasad dostępu.
- **Dane, których ta wersja nie zna.** Gdy plik zawiera nieznane pola lub nieprawidłowe zasady dostępu, które zniknęłyby przy następnym zapisie, Baby Tracker najpierw kopiuje plik do `….before.<czas>` obok niego i zapisuje nazwę kopii w logu. Jeden plik ma jedną kopię, także gdy zapis się nie uda i zostanie powtórzony. W logu nie ma treści dziennika.
- **Kto widzi komunikat.** Administratorzy oraz domownicy, którym czytelne zasady dostępu pozwalają widzieć to dziecko. Imię dziecka i kroki naprawy widzą tylko administratorzy; przy uszkodzonym pliku domownik czyta, że ma poprosić administratora, a w pozostałych przypadkach, że karta sama spróbuje ponownie.
- **Bez dostępu do plików** możesz usunąć dziecko i dodać je ponownie. Nieczytelny plik dziennika zostaje na dysku, a nowe dziecko zaczyna z pustym dziennikiem.

## FAQ

**Do all family members see the same data?**
Entries live in Home Assistant's server-side Store and are shared across browsers.
Each account sees and acts on the features permitted by that child's access rules.
Non-admin accounts can log entries when execution is allowed; hiding the sidebar
does not itself revoke record access.

**Can I use the card without the integration?**
Yes, legacy mode still works: without the backend the card falls back to
browser localStorage (per browser, per device — not shared).

**How do I track more than one child?**
Add one integration entry per child. The card gets a child switcher
automatically.

**Does this send data anywhere?**
The integration does not automatically send child records to external services.
Records stay in Home Assistant or, in legacy mode, this browser's local storage.
An explicit JSON export creates a plaintext file at your chosen download location;
the optional support link opens an external website. The weight and height charts are drawn
client-side from logged measurements, without telemetry or CDN assets.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## Support

If this tool makes your Home Assistant life easier, consider supporting development:

- [Buy Me a Coffee](https://buymeacoffee.com/macsiem)
- [PayPal](https://www.paypal.com/donate/?hosted_button_id=Y967H4PLRBN8W)

The card shows a small support link to administrators. It can be dismissed in the browser or hidden with `show_support: false` in the card configuration.

## License

MIT - see [LICENSE](LICENSE).

### Record command identifiers

Authenticated `ha_baby_tracker/update_entry` and `ha_baby_tracker/delete_entry` commands use `record_id` for the stored record's identifier, alongside `entry_id` and `category`. Home Assistant supplies the numeric request `id`; callers must not replace it with a record identifier. Updates also carry an `entry` patch.

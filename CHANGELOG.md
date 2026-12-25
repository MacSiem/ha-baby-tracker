# Changelog

## 5.4.5 (2026-12-24)

- The README uses the exact Home Assistant menu names, so the steps match what you see: **HACS → ⋮ → Custom repositories**, **Settings → Devices & services → Entities** and **Settings → System → Repairs**.
- Two Polish texts in the card that point to the integration settings now read correctly (w menu Ustawienia → Urządzenia oraz usługi → Baby Tracker).
- A full card for a child with thousands of records now opens and responds quickly. With about 9 000 records in one category it could block the browser for minutes. The card now works out dates and order only when the records, the child, the time zone or the permissions change. What it shows, the order and the days stay the same.
- The card asks Home Assistant for less: an update reads only the changed category instead of all six, and changing the tab no longer reads the diary again. After a lost connection or a failed read everything is read again.
- After a restart of Home Assistant an open card catches up by itself, also when Home Assistant is ready before the integration: while it is visible it tries again after 3, 5 and 10 seconds and then every 30 seconds, without a tap. It also subscribes again, so records added on other devices keep appearing. A child that is only reloading stays on the card, and what you were typing stays in the form, also when Home Assistant draws the dashboard again after the restart. Until the integration answers, the card says that it is not connected yet, not that you have no permission. Compact and Tile cards show the child again after a restart or after it was away, instead of staying on "Checking access…".
- An open card follows changes of children and access without a reload of the page. When an administrator removes or disables a child or changes the household access rules in Baby Tracker, the card hides what is no longer allowed right away. A child that is added, enabled or allowed again appears right away; a visible card with no child to show also asks Home Assistant every 30 seconds. These changes send no `ha_baby_tracker_entry_added` event, so your automations do not run because of them.
- When an administrator changes a user's permissions in Home Assistant itself, Home Assistant sends no notice, but refuses the next read or save. The card then hides the records and checks the access at once. Without a read or save it checks after a lost connection and when it was out of sight for five minutes or more.
- A diary file put back from a backup while Home Assistant runs is now read. Before, Home Assistant reported it as missing, Baby Tracker showed an empty diary and the next record, or removing the child, replaced or deleted the file. The same goes for the access rules and for diaries kept after removing a child.
- A diary file that cannot be read (damaged, no permission, a disk error, or written by a newer version) is no longer shown as an empty diary you can write to. The card and **Settings → Devices & services** say what is wrong and what to do (household members get no administrator steps on the card), nothing is written over the file, and the child comes back by itself or with **Reload** (Wczytaj ponownie) when the file is readable. An open diary window then shows the diary again, and after restoring a full Home Assistant backup the deletion of a kept diary that you confirm in Repairs is no longer skipped. A kept diary whose notice in Repairs is missing because its files were copied to another Home Assistant or because of a hard restart right after the removal stays and gets its notice again. It also stays when Home Assistant set its list of Repairs notices aside as damaged, when that list is missing or cannot be read at the moment Baby Tracker starts, or when the kept diary's own file was away for one start, and a restore you choose while adding a child is no longer undone by an earlier confirmation. See the new README section "A diary file that cannot be read". Unreadable access rules are treated the same way and never fall back to open access by themselves: removing such a child keeps its diary, and after restoring it only administrators see it until new rules are saved.
- An entry is stored once, also when you tap again because the reply of Home Assistant was lost: after a dropped connection, a restart, a disk error or leaving the view. Each entry gets its ID in the card and a repeat uses the same one. When the diary shows that the entry was saved after all, the unchanged form is cleared and Undo is offered. This works for all forms and for the quick buttons of Compact and Tile cards. An older card still open in a browser, actions and voice work as before.
- Without an answer the card, timers and Undo stop waiting after 30 seconds and can be used again.
- The messages "Save was not confirmed" and "Saved" with Undo no longer disappear when Home Assistant draws the dashboard again after a lost connection. The new card shows the last message for the same child and user, up to 30 seconds after it first appeared. In the full card a failed save and a message that Undo did not remove the whole entry stay until the next save or **Close**. The message does not come back after you open another view. This applies to the full card, Compact and Tile. A timer or an Undo cut off by a lost connection now says so too, instead of nothing.
- Undo whose answer was lost can be selected again. For a feeding with its lactation record it always removes both; before, the lactation record could stay. An entry that the card knows was changed since is not removed, and the card says so, also when the other half is already gone. In the full card the message with Undo now has **Close**.
- In the full card the message that Undo removed only part of an entry, or did not remove it, now stays until you select **Close** or save again, also when the card is drawn again, instead of going away after 3.5 seconds (Compact and Tile cards show it for 30 seconds).
- A form you changed while its save was under way is kept whole. The form then says that the previous entry was saved and offers Undo for it, until you save, undo or close the notice. What you typed for another child or before leaving the view also stays (up to 15 minutes, until the page is reloaded).
- When somebody else changed the entry before you repeated its save, the card says so instead of asking you to check the connection.
- One press is one entry. Holding Enter on a button, or tapping it again within a second, no longer saves the same entry again, saves the form that was just cleared, or stops a timer that has just started. After a slow answer the button waits as long again as the answer took, up to a second; a run of quick taps is one entry. If you press while a slow save is still under way, the card says so. This applies to every form, the timers, Undo and the quick buttons of Compact and Tile cards; on the Tile a second tap on L or R (L lub P) no longer opens the diary. **End Sleep** works from about 0.3 seconds after **Start Sleep**. The windows opened from the card are covered too: with **Add to dashboard** a held Enter no longer opens the window and closes it at once, and a second tap does not reach what the window that has just opened shows at that place, such as the box for private fields in **Export Data (JSON)**. The same entry added on purpose a moment later is saved as before, and after a failed save you can try again at once.
- When the reply to a save was lost and the diary then shows the entry, the message about the failure goes away, and the Add button of that form waits 1.5 seconds, unless you type something. If the connection comes back within 30 seconds of that, it waits 1 second more from then; later a reconnect no longer holds any button, and Add for another child is never held. Before, the next tap saved a second, empty entry.
- The messages of the full card now stand under the button they belong to instead of floating over the page, so they no longer cover it. A failed save stays there until the next try or **Close**, also when the card is drawn again. On another tab the message lies over the title of the card, so nothing moves under your finger. In the full card a later message (a failed save, a save still under way, no connection) no longer takes away the **Undo** of the entry saved before: both stand in the page, one below the other on another tab, also after a redraw and after an Undo. Compact and Tile cards do the same: the message stands over the **Undo** until the next try, and opening the choice of a quick button no longer discards it.
- In Compact cards "Saved today" and the last feeding keep a number and its unit together at the end of a line ("0 h", "120 ml").
- Compact and Tile cards count a breastfeeding saved with the timer as the last feeding, like the full card and the "Last feeding" sensor. Before, they could say "No record" beside "Saved today: 1 feed".
- On the Tile a message and **Undo** fit the one row: the button stays on one line, a long message shows what comes before its first full stop or dash (a screen reader reads all of it), and while a message stands the entry beside **Undo** is hidden. Messages say the result first, for example "Not undone: the entry was changed in the meantime."
- On a Compact card a message over **Undo** also shows its first sentence, so the saved entry below it is no longer cut off.
- When the reply to starting or stopping a timer was lost and the card then shows that the timer did start or stop, the message about the failure goes away.
- In Polish the Repairs notice about a kept diary now says "1 wpis", "3 wpisy" or "5 wpisów", and its shorter title fits a phone ("Ola: dziennik do 2027-01-15").
- An entry now has the hour you typed. Before, a diaper with 07:15 added at 22:07 was listed at 22:07. The hour is the clock of Home Assistant, also when the phone is in another time zone; the form then names the zone. An hour up to 5 minutes ahead counts as typed, also across midnight: 00:02 typed at 23:59 is tomorrow 00:02, three minutes ahead. An hour further ahead means yesterday. The form names the other day before you save ("yesterday 23:40", "tomorrow 00:02"). A time you emptied or left unfinished is not replaced by the current hour: the card asks for it, also after it is drawn again or you come back to it. An hour you did not change is the hour of saving. A sleep typed by hand counts from its end, as a timer does. **Recent** lists, **History**, the trends, the "last" sensors, reminders and the actions with `HH:MM` follow the same rule. Entries saved earlier are not changed.
- With a keyboard or a screen reader you keep your place: after Undo, Close, the end of the message, starting or stopping a timer and a redraw of the card, the focus goes to the button you came from or to the active tab. When somebody else starts or stops the sleep, the focus does not go to the opposite button. On a Tile at least 220 px wide **+** stays visible beside the message; a narrower Tile has no **+**. The card does not take the focus when you are somewhere else.
- In the diary opened from Tile and Compact cards, **Close diary** (Zamknij dziennik) is above the diary and no longer narrows it on a phone.
- "ml today" in **Lactation** also counts amounts saved as text with a unit ("80 ml"), as the weekly view does for feedings, and says how many amounts it could not read.
- Buttons you may not use look switched off, also **End Sleep**, **Sleep**, **Left**, **Right** and **Clear**, in both themes. In **History** the type filter shows its whole text on a phone and **Reset filters** is in line with it; in **Config** the help box has the usual gap and **Card view** and **Add to dashboard** have the same line and frame.
- A save fails when the diary file is replaced while that save is under way; a file replaced earlier is read first. Before the first save that would drop fields this version does not know or access rules that are not valid, the file is copied to `….before.<time>` (one copy of one file) and the log names the copy.
- Restoring a kept diary keeps the copy until both the records and the access rules are confirmed on disk. A kept diary put back from a backup gets its notice in Repairs again instead of being deleted at the next start. After the update from 5.4.4 the first start also notes which file of kept diaries it has, so a deletion confirmed in Repairs later is honoured.
- Reading a diary no longer copies it inside Home Assistant, so opening the card and refreshing the sensors of a child with a long history no longer holds up Home Assistant.
- In Polish, the support link and its close button are now in Polish (Opcjonalne wsparcie dla HA Tools), and the Settings tab and the help no longer mix in English words (Sekcja komend głosowych i pomoc są teraz w całości po polsku). The card says "pulpit" instead of "dashboard", as Home Assistant does.
- The voice command steps name the current Home Assistant page in both languages: **Settings → Tools → Assist** (Ustawienia → Narzędzia → Asystent), and the older **Developer tools → Assist** in brackets.
- Styles that no part of the card uses, or that a later rule always replaced, were removed, so the card file stays under 450 KB.
- **Recent Feedings**, **Recent Changes** and the lactation list show the day beside the time of every entry that is not from today, and a bottle has its unit (120 ml). Before, yesterday's entry looked like today's. An open card also moves on at midnight and keeps "Since feeding" up to date.
- The weekly comparison names both weeks instead of showing "10 / 0".
- In **Config**, the file path breaks only after a slash, **Household access** is part of the card, and **Card view** and **Add to dashboard** no longer look switched off. The support link does not touch the edge. The selected tab has a frame in the dark theme. The Polish texts call the integration Baby Tracker, as Home Assistant does.
- The diary window of a child whose file cannot be read stays open and says why. Without the right to read a category the card no longer says that you can view records, and says once in each frame that you have no permission. **Close diary** looks like the other buttons of the card, a long name wraps in **Household access**, and the growth table counts "1 record" or "1 wpis", "3 wpisy", "5 wpisów".
- Entity and action names and saved diaries stay the same; an `HH:MM` given to an action now follows the rule above.
- The Repairs (Problemy) notice about a nearly full diary has a shorter title, so it fits a phone: for example "Ola: diary almost full" (Ola: dziennik prawie pełny).

## 5.4.4 (2026-12-16)

- A record saved on a phone whose clock runs more than five minutes ahead of Home Assistant no longer becomes the "last" one. The "Last feeding" and "Last diaper" sensors (Ostatnie karmienie, Ostatnia pielucha) and the Tile and Compact cards ("since feeding", last feeding and diaper) now count from the latest record that has already happened, like "Since last feeding" and the weekly rhythm already did. The record itself is kept and counts as soon as its time comes. The Tile no longer shows "Check date" in that case.
- The Repairs notice "diary is almost full" (dziennik jest prawie pełny) now says in plain words why it appears, what happens if you do nothing (the oldest records over the limit are removed) and what to do: export the data (Eksport danych JSON) and keep the file as an archive. Category names follow the Home Assistant server language.
- Removing a child no longer deletes its diary at once. Its records and access rules are kept for 30 days. When you add a child again, you can choose to restore the kept diary, shown as name · records · date removed (for example "Ola · 12 · 2026-12-16"), or to start a new empty one (Nowy, pusty dziennik), in each user's own language. Restoring brings back every record. Each kept diary is shown in Repairs (Problemy), for example "Dziennik Ola jest zachowany do 2027-01-15"; selecting it explains how to restore it and offers to delete it now; the notice survives a restart and disappears when the diary is restored, deleted or expires. Kept diaries older than 30 days are deleted when Baby Tracker starts. Removing the last child still cleans up the card resource and panel as before. See "Removing a child" in the README.
- New optional reminders, off by default (Przypomnienia, domyślnie wyłączone). Per child in Options an administrator can choose "Remind when X hours have passed since the last feeding" (Przypomnij, gdy od ostatniego karmienia minie X h) and the same for the last diaper change. Home Assistant then shows one notification per child, replaced instead of stacked, and removes it when the next feeding or diaper is saved. It is not repeated until a new record, not even after a restart. Optionally the same reminder goes to chosen phones or other `notify` services; a missing service is skipped with a warning in the log. "Send a test notification now" shows where a test went. See "Reminders" in the README.
- Empty and unknown values are explained instead of a bare "—": a category hidden by the child's access rules shows "Hidden" (Ukryte) with a hint to ask an administrator; "No record" (Brak wpisu) suggests adding the first one; the weekly view says "No feeding saved yet" (Brak zapisanego karmienia); unknown sleep shows "Unknown" (Nieznany) with the reason (a saved sleep without a duration); a record without a time shows "no time" (bez godziny). When saved records cannot be read the card says to check the connection, and with no child available it says where an administrator adds a child or enables a disabled one. The README explains why a sensor can show Unknown.
- Household members (non-administrators) now see the administrator-only controls in Settings greyed out with the reason, instead of them being missing: "Manage children", "Household access" and "Add to dashboard" (Zarządzaj dziećmi, Dostęp domowników, Dodaj do dashboardu). A category they may read but not log shows a short visible note, not only a tooltip.
- After saving a form in the full card, "Undo" (Cofnij) is offered for 30 seconds. The quick diaper Undo on Compact and Tile cards now also stays for 30 seconds instead of 10, the same as in the other HA Tools. It removes exactly the records that were saved (also the linked lactation record), and tapping it twice sends one request.
- The card file is smaller (about 427 KB instead of 458 KB) and loads a little faster: unused styles from the shared HA Tools design system and unused pagination code were removed. Nothing changes in how the card looks or works.

## 5.4.3 (2026-12-07)

- The Baby Tracker integration is available in HACS. With the card on its own (Dashboard entry, no integration), administrators now see a short note in the full card on what only the integration provides, with a link to the new README section "Move to the integration". The note can be closed and stays closed until the next minor version. Household members, Tile and Compact cards never show it, and the card keeps working with your records in this browser as before.
- Once per minor version, an administrator's session adds one Home Assistant notification that the integration is available (skipped if it is already there). Household members' sessions call no service.
- With the integration installed nothing changes.
- The README has a new section "Move to the integration" / "Przejście na integrację": the HACS steps without copying files or editing resources, and how records kept in the browser are moved into the integration.

## 5.4.2 (2026-12-07)

- Nothing to do when you update. With the Dashboard (card only) entry from HACS and the integration installed together, dashboards load the card from exactly one of them: the newer copy, and the integration's copy when both have the same version. The resource is switched in place, so your dashboards and card settings stay as they are, and it switches again by itself when either is updated or removed. Only the integration's own path and the two HACS card paths (`/hacsfiles/ha-baby-tracker/…` and `/local/community/ha-baby-tracker/…`) are changed; a copy at any other path is left to you.
- The Repairs notice about an old card copy is gone, and an existing one from 5.4.0–5.4.1 is removed after the update.
- The card no longer shows a banner when its version differs from the integration; both work together.
- Without the integration (Dashboard entry only) the card now opens with your records right away; since 5.4.0 it could stay on "Checking access…" until the page was used.
- YAML-managed resources are never edited; the card is added as a frontend module only when your resources do not list a copy that can load.
- The sidebar panel loads the same card copy as your dashboards.
- Disabling or removing the last child hands the card back to the Dashboard entry, if it is still installed, and removes the resource the integration created.
- A difference of up to five minutes between the clocks of Home Assistant and your browser no longer affects "since last feeding", the feeding rhythm, the weekly statistics or timers: an entry a few seconds or minutes "in the future" counts as now.
- The README has a new section "Nothing to do when you update" in English and Polish.

## 5.4.1 (2026-12-05)

- Compact card: the quick button whose choices are open (for example Diaper) is now outlined, so it is clear which panel you are in.
- New actions for automations: `ha_baby_tracker.log_growth` (weight, length and head circumference), `ha_baby_tracker.start_timer` and `ha_baby_tracker.stop_timer` (sleep or breastfeeding timer, like the card) and `ha_baby_tracker.undo_last` (remove the most recent record saved since Home Assistant started). They follow the same per-child access rules as the card and fire the same `ha_baby_tracker_entry_added` event. `log_growth`, `stop_timer` and `undo_last` can return the saved or removed record IDs.
- All actions and their fields now have names, descriptions and option labels in English and Polish in the action editor. Errors such as "nothing to undo" or "timer is not running" are shown in your language.
- The README now lists every entity (including `since_last_feeding`, the diaper buttons, the sleep timer switch and the entry event), the event and all actions, with ready-to-copy automations.
- Smoother updates: when someone logs an entry, the card keeps showing your records while it reloads instead of briefly showing "Loading saved records…" and an empty History. Expanded History records, the focused control and the tab strip position stay as they were, and unchanged lists are no longer redrawn.
- On Compact cards the quick choice and the Undo message now sit in the place of the feeding, diaper and sleep lines without changing the card height, so the cards below no longer jump.
- Long words in history, notes, summaries and buttons now wrap at word boundaries where possible.
- `log_feeding`, `log_diaper` and `log_sleep` now explain what is wrong instead of failing with "Unknown error": an unknown child or device, an invalid time such as 25:99, a sleep end before its start, a missing start/stop choice or stopping a sleep timer that is not running. The messages are in English and Polish. When the child's access rules do not allow the action, it fails with "Unauthorized", as described in the README.
- The Compact card no longer grows by a few pixels when the diaper or breastfeeding choice opens on a narrow card (for example in a Sections column on a wide screen); the choice stays within the card and scrolls there if it needs more room.
- Sleep times on the Sleep tab are shown in whole minutes, for example "1 h 0 min" or "<1 min" instead of "1h 0.05m" or "0h 0m". The "Since last feeding" sensor is shown in whole minutes; its value is unchanged.
- The child list for the card and panel uses the supported Home Assistant device lookups. This avoids deprecation errors on Home Assistant 2026.10 and later and keeps the list working after Home Assistant 2027.8.
- The README now explains that entity IDs are created in your Home Assistant language (for example `sensor.baby_1_od_ostatniego_karmienia` in Polish) and how to find your own IDs before copying an automation example.

## 5.4.0 (2026-12-04)

- Faster cards: the card no longer redraws on every Home Assistant update; it redraws only when the user, connection or language changes, and the theme is read only when it changes. Sleep and feeding timers update once per second.
- One-tap entries on Compact and Tile cards: log a wet, dirty or both diaper with one choice (with Undo for 10 seconds), start or stop sleep with one tap, and start the left or right breastfeeding timer. "More…" still opens the full diary.
- Compact cards no longer cut the feeding, diaper and sleep lines with "…": long values wrap onto the next line. The quick choice and the Undo message briefly take the place of these lines.
- In Sections dashboards a Compact card is now as tall as its content instead of a fixed four-row box, so on a narrow phone it no longer covers the card below it. Its height can therefore differ a little from before. A height you set yourself in the layout editor is kept; the smallest choice is now four rows.
- Children with non-Latin names (for example Аня and Оля) can be added side by side, and names such as Łucja are kept intact. Adding a second child with the same name (any letter case) is refused with a clear message. Existing children are unchanged.
- New "Reconfigure" option to rename a child or correct the date of birth. Entity IDs stay the same. Saving reloads the child once, without a warning in the Home Assistant log.
- Repairs warns when an old copy of the card (for example from v4) is still loaded from dashboard resources and explains how to remove it. The card shows a banner when its version differs from the integration.
- Repairs reminds you to export when a category of records reaches 9 000 of the 10 000 limit. The limit is now described in the README.
- The HACS name is now "Baby Tracker", the same as in Home Assistant.

## 5.3.0 (2026-10-21)

- Align rhythm events with the full-width hour axis at every card width; keep marker strokes readable without changing event times or daily totals.

- Keep explanatory text and field labels at 14px, technical hints at 12px, and Tile within one native 56px row including the Home Assistant border.

- Recent journals now sort saved event/measurement dates instead of import order and respect HA display dates and clocks without changing stored records.
- The Sleep tab uses the shared HA-day midnight split and overlap union; incomplete sleep remains unknown. Diaper and lactation today panels use the same HA calendar.
- Long Tile titles stay in one row with their complete tooltip; mobile navigation retains readable text and selected-state contrast.

- Fixed first-load History readiness after asynchronous backend discovery.
- Kept Compact inside its native four-row Sections allocation at narrow widths; all three labelled actions remain available as accessible icon buttons.
- Increased control text to 14px and corrected primary action contrast in both Home Assistant schemes.
- Native entity policy denials now use Home Assistant's Unauthorized service response while preserving command admission and data.

- Add per-child household access with separate visibility, read and execute rules, revision-checked policy saves, fresh native HA authorization and guarded export snapshots. Preserve the independent administrator repair path.
- Add per-child Tile and Compact cards, a retained Full diary, visual configuration and stable child selection. Open existing entry forms in a native-owned diary dialog, keeping dialog tab navigation local and restoring focus on close.
- Follow HA date, time and time-zone preferences without changing stored calendar days or exact timestamps. Show seven-day rhythm charts and matching tables, split sleep across HA days/DST and keep unknown coverage explicit.
- Expose native daily measurements, diaper buttons, a persistent sleep switch and confirmed entry events through the existing command boundary. Preserve device and entity identities.
- Offer explicit dashboard placement with an inert preview, native dialog ownership across own save remount, one readback after a lost response and exact session-scoped Undo protected from foreign edits. Lovelace compare-before-save is not atomic CAS.
- Enable the policy-filtered sidebar for newly configured children, preserve existing panel settings and URL collisions, and keep denied children out of panel discovery. Keep local browser mode for confirmed absence of the integration.
- Preserve denied-read redaction, stale-response fences, unknown write results, existing forms, timers, migration and reviewed legacy export compatibility.

## 5.1.1 (2026-10-16)

- Keep unfamiliar saved type and side values readable in history, feeding, diaper, growth and lactation lists. Values such as `constructor` and `__proto__` now use the existing raw-label or bullet fallback instead of inherited JavaScript properties.
- Preserve the original saved records, known localized labels and escaped text; this display correction does not migrate or rewrite child data.
- Show the saved numeric value without an assumed unit when a growth measurement has an unfamiliar type; known weight, height and head circumference units remain unchanged.
- Correct the Config instructions to name this integration as the card's automatic registration provider.
- Keep unfamiliar breastfeeding sides readable in recent sessions, recognize both sides, and distinguish missing duration from a saved zero. Escape arbitrary side labels and localize fractional seconds.
- Label the child's name and date of birth in the initial setup form in Polish and English.

## 5.1.0 (2026-10-15)

- Recover server records after Home Assistant startup/reconnect; failed reads remain unconfirmed instead of showing empty totals.
- Keep active timers visible above history filters and use a localized, stable title editor.
- Keep internal cache keys anonymous even when names and birth dates are included in an export.

- Add current/previous Monday–Sunday summaries from saved records. Linked breastfeeding pairs count once; unknown volumes, durations and dates stay explicit. Running timers do not invent saved totals.
- Show weight in kg and height in cm on separate interactive, dated charts with matching Chart/Data views, numeric axes, period filters, keyboard selection and responsive resizing.
- Add full saved-record history with local-day and type filters, older/newest pagination, explicit unknown dates, and reset/empty states. Child changes preserve isolation and active timers.
- Review JSON exports in a native dialog with an editable filename and exact preview. Names and birth dates are opt-in for each export; notes, raw identifiers and arbitrary browser data are excluded. Preserve six categories, readable legacy measurements and both running timers; unreadable legacy entries stay explicitly omitted. This is a reviewed export, not a raw Store backup.
- Preserve the open export dialog, filename, focus and frozen preview during ordinary card updates. A download handoff stays unconfirmed until independently verified.
- Improve touch targets, narrow-container navigation, child-switch focus and truthful save/migration outcomes in Polish and English.

## 5.0.20 (2026-10-08)

- Preserve a resource edited during an ownership write failure; rollback rechecks its current ID, URL and type before deletion.
- Preserve discovered child identities, the selected child and active tab when configuration is reapplied to the same card instance. Home Assistant may recreate the preview or dashboard card during Save, which starts at the first child and Feeding tab.
- Offer an administrator a fresh migration preview from Config after cancellation, without clearing the decision marker or local data. Prevent concurrent prompts and repeat imports after completion.
- Persist exact Lovelace resource creation receipts; preserve manual same-URL resources and duplicates, retain ownership after cleanup failures, and serialize setup/last-child unload.

- Confirm server and browser-only writes before clearing forms or changing timers. Failed saves retain input, history and active timers; immediate timer stops remain stopped after reload, and failed breastfeeding side changes keep the original timer and side.
- Save linked feeding and lactation records atomically. Retrying a save does not duplicate the pair, and a second parent's Start keeps the existing timer; short Stop requests also reach the server.
- Retry failed backend discovery instead of treating a connection error as absence of the integration. Pause saving, profile changes and export until the backend is confirmed; retain genuine browser-only fallback.
- Use atomic, private Store writes with independent readback before acknowledgement. Failed writes leave cached data unchanged.
- Keep children with identical display names separate by config-entry ID. Ignore late reads after child switches or newer updates, and share live changes with authenticated household accounts.
- Validate numeric record timestamps before saving, including the full merged update. Safely read old invalid dates without disabling sensors; preserve historical seconds/milliseconds and the absolute latest event across the repeated autumn hour.
- Count daily diapers, sleep and lactation by local event date, including historical epoch seconds and milliseconds without changing stored records. Preserve local wall-clock defaults and manual sleep intervals during updates, including midnight and daylight-saving changes.
- Preview legacy migration before writing. Refuse ambiguous populated names, skip empty profiles, preserve local bytes, recheck data under the write lock and keep interrupted imports retryable without overwriting new records or duplicating imported records/timers.
- Export all configured children, including unvisited children with identical names, six record categories, running timers and raw legacy browser data. Cancel the download when a server read fails.
- Register one versioned resource in storage-mode dashboards; support YAML mode and preserve manual resources. Offer an administrator-only sidebar as an opt-in option, off by default. An already-open HA page may need one reload after the first child is added.
- Manage configured children through Home Assistant settings while retaining the legacy browser editor without a backend. Preserve focus, selection and keyboard navigation in the card editor and forms.
- Translate the main Polish forms/history labels and correct the multi-child help text. Use the matching 5.0.20 backend and bundled card; require Home Assistant 2025.2 or later.

## 5.0.15 (2026-08-28)

- Isolation: Bento CSS is component-local and cannot be captured from `window.HAToolsBentoCSS` by load order.
- Isolation: persistence is now card-local, removing `window._haToolsPersistence` load-order coupling while retaining existing localStorage keys.
- Isolation: removed the document-wide sibling-card injector and the shared global escape singleton.
- Security: every card value is converted to text before local HTML escaping.
- Tests: prevent cross-card DOM scanning and any future `window._haToolsEsc` dependency.
- UX: restored the donate footer within the Baby Tracker card's own shadow root.

## 5.0.14 (2026-08-27)

- Security: coerce every frontend value to text before HTML escaping, closing the non-string array/object bypass for persisted entries.
- Validation: reject nested entry values at the WebSocket and Store boundaries while keeping scalar strings, numbers, booleans, and null compatible.
- Reliability: avoid `charAt`/`split` crashes on malformed legacy data and render generated YAML as inert text.
- Tests: exercise hostile non-string data through feeding, diaper, sleep, growth, lactation, and generated-YAML rendering in jsdom.
- Packaging: remove the committed agent run log and ignore future `codex-runs` output.

## 5.0.13 (2026-08-21)

- Security: escape every runtime value rendered into the card's HTML, including the configured title, persisted feeding/diaper/sleep/growth data, and lactation values.
- Fix: move the bundled-card existence check off Home Assistant's event loop.
- Compatibility: require Home Assistant 2024.7.0 or later.
- Packaging: remove redundant root card and duplicate logo assets; the integration-bundled card and icon assets are authoritative.

## 5.0.12 (2026-07-18)

- Docs: remove the WHO growth-percentile claim from the README and the card getting-started tip. Growth charts plot the weight and height you log; percentile reference curves are not implemented.

## 5.0.11 (2026-07-18)

- Fix (UI): the small accent dot before section titles no longer detaches from the title text (it was pushed to the opposite edge by the header's flex space-between); it is now pinned next to the title.

## 5.0.10 (2026-07-17)

- Fix (UI): responsive tab bar — tabs stretch to fill the card width and wrap on narrow layouts instead of being pinned to content width and clipped (shared HA Tools tab styling).

## 5.0.10 (2026-07-17)

- Fix (UI): responsive tab bar — tabs stretch to fill the card width and wrap on narrow layouts instead of being pinned to content width and clipped (shared HA Tools tab styling).

## [5.0.8] - 2026-07-12

- Fix: the localStorage→Store migration prompt no longer fires for non-admin users — `migrate_local_data` is admin-only server-side, so their acceptance could only fail silently. Non-admins now get a one-time info toast that an admin can migrate the browser data.
- Fix: a failed migration websocket call now shows an error toast instead of only logging a console warning.

## [5.0.7] - 2026-07-12

- Fix: non-admin household members can now correct and delete entries — `update_entry` and `delete_entry` no longer require admin (matching `add_entry` and timers, which were already open). `migrate_local_data` stays admin-only.

## [5.0.6] - 2026-06-15

- Theme: dark/light now follows the active Home Assistant theme (luminance of --card-background-color) instead of OS prefers-color-scheme.
- Fix: preserve input focus/caret during hass-update re-renders.


## [5.0.5] - 2026-06-15

- Theme: dark/light now follows the active Home Assistant theme (luminance of --card-background-color) instead of OS prefers-color-scheme.
- Fix: preserve input focus/caret during hass-update re-renders.


## [5.0.4] - 2026-06-15

- Theme: dark/light now follows the active Home Assistant theme (luminance of --card-background-color) instead of OS prefers-color-scheme.
- Fix: preserve input focus/caret during hass-update re-renders.


## [5.0.3] - 2026-06-15

- Theme: dark/light now follows the active Home Assistant theme (luminance of --card-background-color) instead of OS prefers-color-scheme.
- Fix: preserve input focus/caret during hass-update re-renders.

## [5.0.2] - 2026-06-13

### Added
- getGridOptions() for correct sizing in HA sections (grid) layout.

# Changelog — Baby & Lactation Tracker

## [5.0.1] - 2026-06-13

### Fixed
- `add_entry` (websocket) and service writes now default `timestamp` server-side (epoch ms, matching the card's `Date.now()`) when the caller omits it, so today-counters and timestamp sensors always count new entries.

## [5.0.0] - 2026-06-12

### Major
- Migrated from a Lovelace-only plugin to a Home Assistant integration.
- Added one config entry and device per child, with server-side Store persistence.
- Added services for feeding, diaper, and sleep logging.
- Added per-child sensors for last feeding, last diaper, feedings today, diapers today, and sleeping state.
- Added websocket API for card data access, entry writes, timers, and localStorage migration.
- Bundled and auto-registered the Lovelace card through the integration frontend path.
- Added HACS integration metadata, hassfest workflow, HACS workflow, translations, and brand assets.

### Compatibility
- Legacy card localStorage fallback remains available when the backend integration is absent.
- WHO percentile and growth chart code remains client-side.

## [4.1.3] - 2026-05-12

### Fixed
- Removed Google Fonts CDN @import (1 occurrence(s)); now uses system font stack with Inter as the preferred locally-installed face.
- Normalized bare `font-family: "Inter", sans-serif` declarations to a complete cross-platform system stack.
- Privacy section in README: claim now matches behaviour (no CDN dependencies).

All notable changes to **Baby & Lactation Tracker** are documented here.

## [4.0.0] - 2026-05-10

### Major
- **Split from `MacSiem/ha-tools` monorepo** into a dedicated standalone HACS plugin.
- Bundled Bento Design System CSS inline — no shared dependency required.
- Inlined `_haToolsEsc` XSS sanitizer.
- Persistence keys migrated to per-tool namespace `ha-baby-tracker-…` (clean break — old data under `ha-tools-…` is **not** migrated automatically).
- Donation/support footer added to the panel.
- Cross-tool discovery banner removed; each tool stands on its own.

### Compatibility

- Home Assistant ≥ 2024.1.0

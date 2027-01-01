# NOVA L6 Pro Live

An independent Home Assistant custom integration for a compatible **Laresar L6 Pro**. It reads local status, draws the reported route and provides optional LAN controls. Status and controls use a direct LAN connection. The Home Assistant Tuya integration is optional and is never accessed.

**1.1.0 · Stable release** — Setup is available in English and German. Device controls, status messages and diagnostic labels currently use German. The controls below are listed with their English meanings.

[Stable release](https://github.com/hendrikesch-svg/home-assistant-laresar-l6-pro/releases/latest) · [MIT license](LICENSE) · [Report an issue](https://github.com/hendrikesch-svg/home-assistant-laresar-l6-pro/issues)

**Before updating** back up your configuration. Keep any private map reference outside the integration folder. If your only copy is `bundled_reference.json`, save it as `/config/nova_l6_reference.json` before replacing the folder. Preserve any existing external reference.

## Compatibility

- One directly connected Laresar L6 Pro, category `sd`, product ID `kl9xqn4whapfiear`, Tuya protocol 3.3. Check the ID before setup. Other models can use the same commands for different purposes.
- Home Assistant must be able to reach the robot at a private IPv4 address. The test target is Core 2026.12.3. Home Assistant installs TinyTuya 1.22.0 and tuya-vacuum 0.1.10 during setup from the manifest.
- Avoid competing local clients. Cloud maps remain a separate opt-in. The robot's own Internet connection is independent of this integration.

## Getting the LAN credentials

1. Check your router's connected devices for the vacuum's IPv4 address and reserve that address. Keep the existing pairing.
2. If you already have the device ID and local key, skip the wizard. Otherwise use the [TinyTuya setup wizard](https://github.com/jasonacox/tinytuya#setup-wizard---getting-local-keys) on a trusted computer. Create a Tuya developer project for the app account's data center, enable IoT Core and Authorization, and link your own Smart Life account using the QR code. Check the device ID and product ID in the linked device list.
3. In a private directory with a Python virtual environment, run `python -m pip install tinytuya==1.22.0`, then `python -m tinytuya wizard -no-poll`. Supply the project's Access ID, Access Secret, region and device ID locally. This initial lookup uses Tuya cloud access. Check project permissions and terms before use.
4. Match the vacuum in `devices.json`. Use its `id` and 16-character `key`. The project secret and app password are not the local key. Protect the wizard output, configuration, terminal history and backups. Never post these files or keys in a support request. Re-pairing can change the key.

## HACS installation

In HACS, search for **NOVA L6 Pro Live**. If it is missing, add `https://github.com/hendrikesch-svg/home-assistant-laresar-l6-pro` under **Custom repositories** as an **Integration**. Download v1.1.0, restart Home Assistant and follow steps 2–5 below. Existing users should [keep their entry and upgrade in place](#updating-to-110).

## Manual installation

Extract [nova_l6_live-1.1.0.zip](https://github.com/hendrikesch-svg/home-assistant-laresar-l6-pro/releases/download/v1.1.0/nova_l6_live-1.1.0.zip). If you already use this integration, follow [the upgrade instructions](#updating-to-110) and keep the existing entry.

1. Back up Home Assistant. Copy the complete `custom_components/nova_l6_live` folder into the Home Assistant configuration directory under `custom_components`. Check that `manifest.json` is directly inside `nova_l6_live`.
2. Restart Home Assistant. Open **Settings → Devices & services → Add integration** and search for **NOVA L6 Pro Live**.
3. Enter the device ID and IPv4 address. Use the password field for the local key. Confirm the product ID. Setup requests status only. It checks the returned ID when present and verifies the expected types for data points 101, 102, 105, 106, 122 and 139. This check alone cannot prove the product ID. The key is stored in the Home Assistant config entry. Protect access to your configuration and backups.
4. On the device page, enable **LAN-Dauerempfang** for continuous reception. Wait for **LAN-Empfangsart** to show **Dauerempfang aktiv**. With the switch off, LAN mode polls about every 30 seconds.
5. For a first test, keep the robot in sight and its physical controls accessible. Enable **Lokale Steuerung** only when ready to allow commands from Home Assistant users and automations. Enabling this switch by itself sends no movement command.

## Controls

On the L6 device page, **Robotersteuerung** opens a local dialog with five tabs. **Reinigen** groups suction, cleaning and mopping options. **Fahren** opens the direction pad with a central stop button. **Karte**, **Wartung** and **Gerät** group images, maintenance and device settings. Expand **Einzelentitäten anzeigen** in each section for the original rows described below.

The integration registers controls.js through the Home Assistant frontend. Install the entire integration directory and reload the browser after restarting Core. The module uses internal device-page elements from frontend 20261125.7 and may require adjustment with later HA updates. It leaves original cards in place and only collapses matching rows when the custom view is mounted. Other devices and normal more-info dialogs elsewhere keep their usual layout. No commands are sent by opening the dialog.

| Device label | Function |
|---|---|
| ★ Robotersteuerung | Start, pause, resume, return, locate and suction level |
| Fernsteuerung | Forward, left, stop, right and backward. Requires active local control and a clear, supervised area |
| Reinigung · Intensivreinigung (Y-Modus) | Independent Y-mode switch on DP 139 |
| Reinigung · Nur wischen | Mop-only mode, DP 141. Use the mop attachment |
| Reinigung · Individueller Raummodus | Use custom room settings from the app, DP 144 |
| Station · Absaughäufigkeit | DP 136. Stufe 0 disables automatic emptying. Stufe 1, 2 and 3 mean after every first, second or third cleaning. Existing HA option strings remain stable. |
| LAN · Karte abrufen / Fahrspur abrufen / Karte und Fahrspur abrufen | One local request on DP 125, no developer project |
| Wartung · Restlaufzeiten abrufen | DP 115 gettime |
| Reinigung · Teppichbooster | Automatically increase suction on carpet |
| Reinigung · Tiefenreinigung | Deep cleaning. The robot may reset this when docking |
| Reinigung · Wassermenge | Low, medium or high water setting. Wiping requires the mop attachment |
| Fleckenreinigung | Start spot cleaning at the current position from the driving tab |
| Station · Staub absaugen | Request emptying while charging or fully charged. Check docking, bag and cover first. Allow 60 seconds between requests |
| Ton · Sprachlautstärke | Voice volume from 0 (mute) to 10 |

The vacuum entity reports carpet boost, deep cleaning, water level and mop attachment as read-only attributes. Suction levels are Leicht, Normal, Stark and Sehr stark. Locate is available at rest or paused. Allow 10 seconds between requests. Lifetime count, area and duration appear under Sensors. Data completeness and the zone preview appear under Diagnostics.

### Upgrading automations

The first upgrade from a version before 0.90 disables the five duplicate entities below unless custom-named. Existing registry entries are retained. Before updating, move dependent automations to these actions on the vacuum entity. You can also re-enable individual entities in Home Assistant if needed.

| Previous standalone control | Vacuum action |
|---|---|
| Reinigung starten / fortsetzen | `vacuum.start` |
| Reinigung pausieren | `vacuum.pause` |
| Zur Ladestation | `vacuum.return_to_base` |
| Roboter suchen | `vacuum.locate` |
| Saugstärke | `vacuum.set_fan_speed` with `fan_speed` set to one of the four levels |

Buttons are unavailable when the current state rules out the action. Settings require live device feedback. Each request checks the device and waits for a matching status. A timeout leaves the outcome uncertain. Check the robot before trying again. There is no automatic command replay or cloud command fallback.

**Steuerungsfreigabe beibehalten** restores control permission after a reload or restart. This is opt-in. Turning off local control or continuous reception clears this preference. Revoking permission does not stop a robot already moving. Schedules remain managed by the vendor app.

## Maintenance and local requests

The device may return no counters. In **Wartung → Lokale Restlaufzeit**, an administrator can enter remaining hours from Smart Life. This stores an independent estimate per part based on total cleaning time. Use 0 for an exhausted part. The maximum is 150 hours for the filter and side brush or 300 for the main brush. The dialog offers hardware resets only for LAN values below 100%. A local entry never sends a hardware reset.

After servicing the robot, press **Wartung vermerken** once under Configuration. This replaces the previous local reference with the current time and available lifetime totals in the Home Assistant config entry. **Wartung (lokal)** shows operating hours since that reference. Its attributes include area and cleaning count differences when available. It sends no device command and does not estimate remaining filter life. Check the reference if a device counter decreases.

To track parts independently, run the administrator action below after servicing one part. Use filter, side_brush or main_brush. The action replaces only that part's local reference. It requires a working LAN connection and a lifetime cleaning time. It does not write to the robot. Read local_part_usage or the lokale_teile attribute on the local maintenance sensor. A missing or decreased total is reported explicitly.

```yaml
action: nova_l6_live.mark_part_serviced
data:
  part: filter
```

Find and empty are regular local controls. Both may be loud. The device can act without sending a matching acknowledgment. Check the physical result before retrying. The vacuum dialog includes the last command under `letzter_befehl`. Review automations targeting existing button IDs before upgrading, since these actions no longer require a separate test switch.

The maintenance button requests DP 115 gettime and requests missing DPs once via updatedps, followed by a status refresh. DP 119 is the side brush (540000), 120 the main brush (1080000) and 121 the filter (540000). Displayed hours assume seconds based on the app showing 150 h for a full filter and side brush. Check source and reception time. A missing sample stays unknown and a silent request preserves the last valid value in memory.

Only after physically replacing a part, with charging reported, select that part in **Wartung · Ersetztes Teil wählen**. Confirm within 45 seconds using **Wartung · Teilezähler zurücksetzen**. This sends a real reset for one hardware counter. Leave the choice empty to cancel. A fresh maximum is required for positive feedback. A timeout does not prove a reset failed. Check Smart Life before any further action. The local service marker remains independent.

DP 125 has a shared ten-second cooldown. The buttons request map, path or both. Route samples use the existing trace. A complete compatible 20004 response on DP 123, 124 or 127 is displayed separately as **Karte · Letzter LAN-Empfang** until reload. Its timestamp identifies the last reception, not a verified floor. The request never replaces a saved reference. Inspect letzter_befehl for short-term feedback. Later packets can still arrive. The decoder was tested with an archive companion sent through simulated LAN input. Actual response format and availability on this device are unverified.

## Time settings and optional local scheduling

**Gerät** displays the latest quiet window and cleaning timer independently. Edit both in Smart Life. Times can be stale. The obsolete DP 113 switch has been retired.

**Zeitplan · Letzte Meldung** shows the last received schedule report and local times. Its attributes distinguish cleaning starts and possible quiet windows. After a reload, open the relevant Smart Life page to prompt a report. A quiet window can be displayed while the switch is off. A missing or partial report cannot establish that all device timers are disabled. The sensor state may expose a schedule time to Home Assistant history.

For device-based scheduling, continue using Smart Life. The integration does not write device schedules. For optional Home Assistant scheduling, disable all cleaning timers in Smart Life first. The blueprint requires continuous LAN reception, local control and a running Home Assistant instance.

1. Copy the included file to `config/blueprints/automation/nova_l6_live/docked_cleaning.yaml` relative to the parent of the configuration directory. The blueprints directory is next to custom_components.
2. Reload automations or restart Home Assistant. Create one automation from **L6 Pro · Scheduled cleaning from the dock**. Choose the local time and at least one weekday. Saving an enabled automation permits movement at that time.
3. The action `nova_l6_live.start_from_dock` starts whole-floor cleaning immediately at the current suction setting. It requires a reported charging state, no fault, a fresh explicit quiet-hours OFF signal and no detected cleaning timer or unclassified schedule entry since integration load. An enabled quiet switch blocks it even outside the interval. A missed start is not retried. The action reserves one attempt per Home Assistant local calendar day across automations, with a minimum gap of 60 seconds. It saves the date and UTC timestamp in private Home Assistant storage before sending. If verification fails, no command is issued. A failed final LAN check or uncertain delivery can use up the day’s attempt. Ordinary manual vacuum controls remain available.

A partial quiet-hours report cannot clear a detected timer. After removing device timers, verify the schedule in Smart Life and reload the integration. A reload clears the observed timer flag and retains the daily reservation. The integration cannot detect timers the device has never reported.

Activity on a device timer can go unreported. Avoid overlapping scheduling systems. Keep the correct map active in the vendor app. No automation is created by installing the integration.

## Cleaning modes and remote driving

### Movement commands tested on hardware

The maintainer tested the following controls on a **Laresar L6 Pro running firmware 2990**. The first three commands were tested with **1.1.0** installed.

| Command | Observed result |
| --- | --- |
| Single-room cleaning (`nova_l6_live.clean_room`) | The robot cleaned the selected room. |
| Spot cleaning (`vacuum.clean_spot`, DP 104) | The robot started spot cleaning at its current position. |
| Manual driving (hold a direction, DP 111) | The robot moved in the selected direction while the control was held and stopped on release. |
| Intensive cleaning (Intensivreinigung / Y-Modus, DP 139) | The robot responded to the Y-mode switch in Home Assistant. |

These observations apply to the tested unit and firmware. They do not establish stopping times or behavior during a network failure. Keep the robot in sight and the physical stop within reach when driving.

### Cleaning modes

**Intensivreinigung (Y-Modus)** is a native switch under Controls. App toggles confirmed the boolean on LAN DP 139. Deep cleaning uses DP 142 independently. Upgrades keep the previous sensor hidden for automation compatibility. **Betriebszustand** shows Fernsteuerung for remote driving and Punktreinigung for spot cleaning. During remote driving the standard HA vacuum activity is unknown. Use the operating sensor or the vacuum attributes fernsteuerung and betriebszustand. The return-to-base command remains available during manual driving.

**Fleckenreinigung** requests `vacuum.clean_spot` at the current position via DP 104. It leaves the Y and deep cleaning switches unchanged. Starting from pause may end the previous job.

### Manual driving

The direction pad calls native buttons for short impulses. The device page also supports holding a direction with a pointer as an HA administrator. The product profile uses DP 111 (remote_ctrl). Local control and continuous LAN reception must be enabled. Only use when idle, charging or in remote mode. Return to the station separately.

Use only under direct supervision on clear, level ground away from stairs. Keep the physical stop accessible. A tap requests one movement followed by a stop after roughly 220 ms. Stop interrupts the wait. Network latency or disconnection can delay or prevent delivery. A successful send cannot prove physical stopping. While held, the UI renews a short session every 140 ms. The backend repeats movement only on fresh renewals and attempts a stop on release, after 550 ms without a renewal or at the 6 s limit. The internal drive_hold service requires administrator access. Do not schedule it. The device may independently stop earlier. If a stop fails, intervene at the robot immediately. Further movement via the buttons is inhibited within this session until a separate stop send succeeds. Never rely on app zones or a network stop for safety.

The passive LAN receiver skips a second blocking read after an empty acknowledgement. Only local reports contribute to status. An acknowledgement alone cannot verify physical emptying.

## Native device page

The standard device page is the only interface. No custom panel, external web server or dashboard dependency is installed. Open Robotersteuerung for controls or expand Einzelentitäten anzeigen for entity details. Open **Betriebszustand** for operating state, map context and selected modes. **Letzte Reinigung** shows the completion time and details. Confirmed daily schedules show local hours and minutes, with device-reported seconds in the details. A missing report after restart does not mean a schedule is disabled.

**Fahrspur** and **Letzte Fahrspur** show the private image with local timestamps, area, device-reported cleaning time and battery when a corresponding run is available. Pre-upgrade PNGs remain readable in their original format. Images are served through HA. The unmodified original map is never published. The percentages refer to path samples received, not floor coverage. Local maintenance details depend on the markers you set. No bag fill level is inferred.

## Automatic map display

No learning step is required. A conflicting named room list suppresses the reference. In the estimated view, a fresh complete zone snapshot during a whole-floor run can add restrictions and dashed virtual walls. Use Smart Life to verify restrictions and edit the actual map. The experimental learning action from 0.99.7 is removed. Previously learned maps are ignored.

**Fahrspur** updates from incoming LAN path packets. The default view estimates a separate footprint for each path. The rendering uses a radius of 145 device units for display. It skips joins over missing indexes or jumps above 450 units. It does not measure swept area or accumulate unrelated runs across floors. An existing saved PNG keeps its previous appearance until a new run is saved.

### Optional local reference

A calibrated reference file is optional and private. None is distributed with the community package. Put nova_l6_reference.json beside configuration.yaml and restart HA. The personal build also includes bundled_reference.json inside the integration. It is used only if the configuration file is absent. Remove both to disable. The reference image shows the saved map and may show a compatible estimated path even if station departure was missed. A room conflict suppresses that overlay. The main trace retains strict departure checks. No room actions are authorized by an image.

The JSON object uses integer `version` 1. The `grid` is a list of equal-length strings (10–600 rows and columns). Use 0 for outside, a dot for neutral cells and digits 1–9 for one-based entries in `rooms`, an array of [name, label_x, label_y] arrays. Coordinates are in cells from top left, with y increasing downwards. Set `origin` to the grid point corresponding to robot coordinate zero, `units` to device units per cell, and `station` and `start` to the dock and expected initial path point respectively. Each point is [x, y]. Project device coordinates with x added and y subtracted after dividing by units. Optional `walls` and `restricted` contain [x1, y1, x2, y2] arrays for line endpoints and top-left to bottom-right rectangles respectively. See tests/test_reference.py for synthetic data. Maximum size is 250000 bytes.

An optional boolean `full_scan` allows matching a reset scan starting near the coordinate origin after a verified departure. Without matching landmarks it requires at least 1800 points, substantial coverage across both grid axes, at least three distinct room masks and a 95% sample fit. Empty path announcements cannot consume the observed departure.

Optional `room_ids` is an array of unique integer device IDs in the order of the room labels. This enables read-only zone updates from a complete device snapshot with the same room names and IDs. A matching empty list clears displayed restrictions. A partial edit, missing geometry or mismatched room list hides the overlay of restrictions until a new full snapshot. The route and room masks remain estimates. After reload the template supplies the initial restrictions. Check `reference_zones` for `reference`, `lan_snapshot` or `unverified`. The app and device remain authoritative.

Keep the file, route images, saved PNG and backups private. The reference is user-managed and persists after integration removal. A prior saved PNG may still contain the layout after removal of the reference file.

### Local backup recovery

The native reference and LAN route work without a developer subscription. No automatic developer calls occur during setup or use, even after upgrading with saved credentials. Updated room boundaries require an updated reference.

With Python 3.11+ run `python rebuild_reference.py originals.zip new.json` from the extracted package. Supply a trusted ZIP containing exactly one supported pair of numeric timestamp files ending in -map.txt and -record.txt with the same prefix. The offline tool refuses to overwrite files. It omits the historical path and optional cloud catalog tag. Keep the output private. Install it as nova_l6_reference.json beside configuration.yaml and restart HA.

### Optional manual Tuya cloud maps

Cloud maps are off by default. Local path rendering needs no developer project. The cloud reader uses a separate Tuya developer project with the linked vacuum and [Robot Vacuum Open API access](https://developer.tuya.com/en/docs/cloud/sweeping-robot-open-service?id=Kb9pe2qhtjb6f). Verify project access and quotas before enabling. The device's map format and cloud permissions need verification on actual hardware.

1. In Home Assistant, open the integration entry menu and choose **Reconfigure → Tuya maps (experimental)**. Select the project's Central Europe or Western Europe data center. Enter the project's Access ID and Access Secret. Never enter a Smart Life password. These credentials are stored in the HA config entry and may be present in backups.
2. Enable manual access and save. The admin action `nova_l6_live.refresh_map` requests a new catalog and view once. Each explicit fetch may use multiple API calls. The action returns disabled if access is off.
3. **Karte · Tuya** displays the result. Selecting a record in **Karte · Ansicht** also requests a download. Avoid targeting these actions with automations to keep quota usage at zero. This view never activates a floor on the robot. Edit and activate maps in Smart Life.
4. To remove the project credentials, turn retrieval off in **Reconfigure → Tuya maps (experimental)** and save. Existing backups may retain earlier credentials. Cloud map images are kept in memory only. Archive timestamps can appear in HA state history.

L6 archives are decoded independently of their filename or content type. The reader accepts a bounded gzip/tar containing AreaSetting, segMapFram, Charger and optionally PathAndPos. It also reads type 20004 JSON maps. The 50 mm raster and indexed path share device coordinates. A companion raster is used only after checking the map ID and the alignment of the labelled cells. Unknown formats remain unsupported. The archive is never extracted to disk. Up to nine named rooms are supported.

With a unique filename match, an archive preview is available if the live endpoint has no usable image. It is labelled as an archive and the original live status is in cloud_map.live_status. Manual selection is display-only. A private reference may include a catalog_tag with the SHA-256 digest of the saved record basename to identify that specific file before a LAN catalog arrives. Cloud images do not change the local reference.

The separate legacy reader accepts PNG and JPEG files and attempts supported compressed Tuya layouts (versions 0, 1 and 152). The binary parser limits files to 32 KiB and bitmaps to 400,000 pixels. A route is drawn only from the same live or archive reply with a matching nonzero identifier and in-bounds points. LAN points and cloud images stay separate because their coordinate alignment is unverified. No cloud map file is served from a public directory.

Check the private action `nova_l6_live.read_robot_data` under `cloud_map`. `layout_and_path` means both were rendered. `layout`, `layout_only` or `image` indicate a map without a separately verified route. `no_layout` means the response lacked a layout. `unsupported_layout_…_bytes` reports a file size only. `host_rejected` indicates an unrecognized download host. `api_…` reports a numeric Tuya error. `fetch_failed` may indicate a dependency, network or format issue. Never share credentials, signed links or original map files in public issues.

## Zone preview

**Zonen · Letzte Meldung** renders geometry from one received zone list or edit without requiring a cleaning run. Red indicates a cleaning restriction, blue a mopping restriction, grey an unclassified polygon and gold a line candidate. A line does not establish a working virtual wall. This view may be partial. It contains no cloud floor plan and does not determine the current physical location. An empty list clears the preview. Treat images and schedule data as private.

Diagnostics record the receipt time and recognized field names and types of DP 127 reports of type 21002. The schedule values themselves are omitted. Reports can repeat even if no setting changed.

When a type 21004 report contains a valid autoAreaValue list, diagnostics retain up to twelve timestamped summaries with the data point and counts of areas, nonzero outlines, zero-filled placeholders and sweep-only entries. The summary excludes names, IDs and coordinates. Reports can recur for the same map. The integration does not infer a current location, assign rooms or change maps.

## Experimental single-room vacuuming

This action can start movement immediately. The command format was derived from a device report and [tested on a physical L6 Pro](#movement-commands-tested-on-hardware). Supervise the first trial and use the physical pause button if the robot starts the wrong task. Keep the vendor app responsible for selecting and editing maps.

1. With the robot charging, verify the correct working map and room in Smart Life. Open map management to prompt a report. A map identifier cannot verify the physical location.
2. With continuous LAN reception and local control enabled, run the read action below. Match the desired ID in last_room_list to room_test.room_ids. A null room_test means no eligible fresh snapshot is available. The integration requires a positive working map ID, valid room and restriction lists, and a normal sweep-only room. Placeholder map IDs such as -1 cannot be used.
3. As an administrator, run the following action once after replacing both placeholders. Keep the reference quoted. A reference expires after 180 seconds and is consumed before transmission. Changes to the reported room configuration, leaving the dock or reconnecting can invalidate it.

```yaml
action: nova_l6_live.clean_room
data:
  map_ref: "REPLACE_WITH_REFERENCE"
  room_id: REPLACE_WITH_INTEGER
  confirm: true
```

This action uses its own explicit confirmation. There is no automatic retry or fallback to whole-floor cleaning. Confirmation requires both selectroom activity and a matching new selection report. An error may mean an acknowledgment is missing even while cleaning is underway. Check the device before another attempt. The action does not write or restore maps.

During a room run, the existing route image can show red cleaning restrictions and purple no-mop restrictions. Display requires a reported selection followed by a new path within 15 seconds and a matching room and zone report while cleaning. This association is based on timing and reported identifiers. The path itself has no map ID. A whole-floor run clears overlays. Saved route images can include zones. The image is for observation only.

## Reading robot reports

Use **Developer Tools → Actions** to run `nova_l6_live.read_robot_data` without parameters. The action requires administrator privileges for user calls. It returns cached data only. It never sends requests to the robot. One configured robot is supported.

| Response | Meaning |
|---|---|
| room_test | Short-lived working map reference, eligible room IDs and remaining seconds, when available. |
| last_room_list | Last received DP 127 type 21004 area list, including device-supplied names, numbers, cleaning settings and geometry classification. A placeholder has only zero coordinates. No floor plan is generated. |
| recent_runs | Up to eight counted runs observed since setup, including runs ending away from the dock. Only the latest summary persists after reload. |
| map_reports | Up to 96 recent DP 127 metadata records. Fields show list lengths or value types. Candidate IDs come from explicit numeric fields and do not establish which room was cleaned. Aliases are temporary and can refer to multiple maps in one message. |
| map_changes | Number of observed type 21004 map identifier changes since setup. The first identifier establishes a baseline. A change discards previous room and segment data. |
| last_segment_report | The last segment list. A nested type 21023 selection paired with type 21005 reAppointClean is marked room_selection. Room names require a matching map identifier. This records a request, not completion. |
| map_observations | Historical, in-memory evidence only. The last nonempty room list and the last type 21003 edit are independent and may belong to different maps. The pending_after field identifies the latest invalidating report while a new snapshot is pending. |
| map_context | Compares the last working snapshot with the last verified catalog. Only a unique positive integer ID match returns an upload time. A match never verifies physical location. |
| timer_or_unknown_seen_since_load | A cleaning entry, unclassified entry or malformed schedule list has been seen since loading the integration. This blocks scheduled starts. |
| saved_maps | Last successful getMapsInfo catalog count and upload timestamps in UTC. No file names or download links. |
| map_operations | Up to 32 observed list, save and split responses, including failure codes. |
| restricted_zones | Last valid type 21004 restriction list. Coordinates are private. The all restriction excludes cleaning and mop excludes mopping. An empty list means no zones were listed. A null result means no usable data. |
| time_report_21002 | Latest usable report. Numeric start and end fields are seconds from local midnight. Entries with cleanMode are cleaning schedules. Other intervals can be quiet windows. Raw flags and day codes are preserved without inferring activation or weekday numbering. A report can be partial. |
| quiet_hours_switch | Last available DP 113 switch value, independent of the reported interval. |
| last_zone_report | Latest recognized zone list, including nested edits. Coordinates are private. A line is a geometric candidate. Its effect on the robot is unverified. Only a separate full snapshot can authorize a room command. |
| local_part_usage | Locally marked parts and elapsed cleaning hours, independent of manufacturer estimates. |
| counter_reports | Raw values of DP 119–121 when available. Side brush, main brush and filter, respectively. Raw unit unspecified. |
| lan_device_info | Reported firmware versions and raw signal value when available. |
| fault_changes | Up to 16 recent fault transitions including recovery. Hints for 32768 and 1048576 are provisional. |
| last_cleaning | Latest stored cleaning summary when available. |

The report cache resets on reload. Last cleaning is stored separately. A missing value means no usable report has arrived. Service responses may contain private zone coordinates, room names and clock settings. Keep responses and automation traces private. The integration does not include those values in its diagnostic summary.

### Automation events

- `nova_l6_live_fault_changed` carries `previous_code`, `code`, `utc` and `config_entry_id`. Zero means cleared. An initial zero and repeated identical codes are suppressed. Multiple transitions can arrive in a single LAN update.
- `nova_l6_live_map_changed` carries `change_number`, `utc` and `config_entry_id`. It indicates a changed reported identifier, which may result from remapping. It does not identify a physical room.

## Status, routes and storage

- **Betriebszustand** shows detailed activity. The vacuum dialog uses idle while the device reports charging or fully charged.
- **Reinigungsdauer** is reported in minutes, **Gesamtdauer** in hours and area in square metres. Device counters may be rounded or updated at different times. **Fehlerstatus** provides a code and, for selected codes, a troubleshooting suggestion. These suggestions are provisional.
- **Fahrspur** displays the latest in-memory trajectory. In the default view a blue band estimates travel coverage. Gold marks the first point and a dark marker shows the latest indexed point. Missing samples are not joined. **Fahrspurabdeckung** measures unique positions received against the largest reported point count. It measures data completeness, not floor coverage. The band includes transit and return travel. It cannot establish room boundaries.
- **Letzte Reinigung** records one summary when cleaning, a one-step count increase and a resting state (idle, standby or charging) have been observed. The timestamp marks local confirmation. A counted run can include an interrupted cleaning. Optional positive lifetime counter differences are reported separately as zaehler_sekunden and zaehler_m2. Short uncounted trips and interrupted monitoring can leave the previous summary in place.
- **Letzte Fahrspur speichern** optionally saves one PNG with the latest confirmed run. Only enable it if you want a route stored locally. Turning it off clears the saved image from integration storage. The summary remains. Removing the integration removes its own store. Recorder history, caches and backups have separate retention.

## Privacy and troubleshooting

Route images can reveal room layouts. Access them through Home Assistant and protect image URLs and backups. The component stores the local key, device ID and approved LAN address in its config entry. The optional PNG and summary are stored in Home Assistant storage. The diagnostics export includes filtered zone shapes and counts, recent run summaries and filtered map field metadata. It omits candidate IDs, raw paths, coordinates, file URLs, images and device keys. It may still reveal activity times, commands and Home Assistant system metadata. Review and redact exports before sharing.

Check the IP reservation, local key, network reachability and product ID. Disable competing LAN adapters and TinyTuya debug logging. For an address or key change, switch off local control and continuous reception, then choose **Reconfigure → LAN connection**. Keep the same device ID. If the device ID changes, do not transfer the old map or history to another robot.

## Updating to 1.1.0

From RC1 or RC2, back up your configuration and turn off local control and automatic control restoration. Replace the component folder and restart Home Assistant. Keep the existing entry and credentials. Refresh the browser and verify both version labels. No new pairing is needed.

For upgrades from 1.0.x:

1. Back up Home Assistant, the old component and any private reference. Obtain the credentials first. Disable robot automations and local control before updating. Keep the existing entry and any existing Tuya setup for rollback.
2. Replace the component folder, restart Home Assistant and complete the reauthentication prompt in Repairs. If needed, use **Reconfigure** on the existing entry. Earlier versions stored no local key in this entry. Enter the credentials for the same robot. Existing entries without a saved target cannot automatically identify a replacement.
3. Entry ID, robot identifier, entity unique IDs, listening preference and history storage keys remain unchanged. The option to restore control is switched off after LAN setup. Reload the browser and verify both version labels.
4. Compare operating state (DP 105), battery (106) and faults (122) with the actual robot. Confirm the route and counters during a supervised run. The old Tuya push timestamp is retired. DP 3 mode and maintenance values without LAN reports may be unknown. Use **Betriebszustand** for operating state. Check automations before enabling them.
5. Check room and spot cleaning under direct supervision. Always supervise manual driving. Do not test stopping by disconnecting a moving robot.

To roll back, restore the pre-update backup including the previous configuration and component. No firmware changes are required.

## Limits

This integration does not manage floor plans, room assignments, cleaning schedules or voice pack installation. A charging status alone cannot confirm dust collection. **Wischaufsatz montiert** reports attachment detection. It does not measure water level or confirm active mopping. The device integration is independent of the manufacturer.

### Reception timestamps in 0.51

Open **LAN-Empfangsart** or **Datenquelle** for the last local reception time. Diagnostics include the UTC timestamp. Existing logbook history remains intact.

## Interpreting map reports

After moving the vacuum, verify the active floor in Smart Life before using a room command. The device can report charging while still showing another floor. The integration never changes the active map. A room reference expires after three minutes and is invalidated on a reported geometry change.

| map_context.status | Interpretation |
| --- | --- |
| no_snapshot | No working map report has arrived. |
| awaiting_snapshot | A map edit was reported. Wait for fresh room and zone data. |
| unusable_working_id | The working identifier is missing, a placeholder or not a positive integer. |
| catalog_unverified | The catalog is missing, incomplete or needs refreshing after a save or failed query. |
| no_id_match | Working and saved identifiers differ. They may use different numbering systems. |
| ambiguous | More than one saved record has the working identifier. |
| unique_id_match | Exactly one saved record shares the identifier. The upload time may predate edits. |

## Development tests

The community archive includes synthetic tests. From the repository root in an environment with Home Assistant Core 2026.12.3 and the integration dependencies installed, run `python -m unittest discover -s tests`. No vacuum, account or captured logs are required.

## Interpreting zone edits

The private read action retains one nonempty room list and one parsed zone edit until replaced or reloaded. These records can contain names and coordinates. They never authorize a room command or supply an overlay. A subsequent empty edit replaces the earlier edit. A reported four-point polygon gets a shape hint based on the longest side and perpendicular span. A ratio of 12 or more is marked `narrow_polygon` for investigation. Only an explicit boolean `isWall` is carried over as `is_wall`. A true flag identifies a reported virtual wall. The shape hint alone is inconclusive. Room labels encoded as plus-separated base-36 code points are decoded for display. Diagnostic event summaries contain shape information without vertices.


## Reporting issues

Include your Home Assistant version, UI and module versions, firmware version and a short description of the unexpected behavior. Remove personal identifiers, map data, keys, signed URLs and credentials. Avoid posting complete diagnostic exports.

## License

This project is distributed under the [MIT License](LICENSE). Third-party dependencies retain their respective licenses.

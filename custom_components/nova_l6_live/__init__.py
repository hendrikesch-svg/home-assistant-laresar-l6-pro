"""LAN status and optional supervised control."""

import asyncio
import logging
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from homeassistant.components.tuya.const import TUYA_HA_SIGNAL_UPDATE_ENTITY
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .history import History
from .model import DOMAIN, contract, find, host_for, values
from .stream import InvalidReply, Stream

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [
    Platform.SENSOR,
    Platform.VACUUM,
    Platform.SWITCH,
    Platform.IMAGE,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.BUTTON,
]
LOG = logging.getLogger(__name__)


async def async_setup_entry(hass, entry):
    dev = find(hass)
    if dev is None:
        raise ConfigEntryNotReady("Tuya L6 Pro wird erwartet")
    stream = Stream()

    async def stop():
        coordinator.control.clear_part()
        coordinator.control.enabled = False
        coordinator.control.drive.interrupt.set()
        await hass.async_add_executor_job(stream.stop)

    entry.async_on_unload(stop)
    target = dev.id
    lan = entry.data["lan"]
    host = entry.data["host"]
    if lan:
        from .reference import FILE, configured_reference

        stream.trace.reference = await hass.async_add_executor_job(
            configured_reference, hass.config.path(FILE),
            hass.config.path("custom_components", DOMAIN, "bundled_reference.json"),
        )
    last_lan = None
    last_push = None

    def cloud_source(device):
        if not device.online:
            return "Keine Verbindung"
        for config in hass.config_entries.async_entries("tuya"):
            if config.state.value != "loaded":
                continue
            manager = config.runtime_data.manager
            if manager.device_map.get(target) is device:
                client = getattr(manager.mq, "client", None)
                if client and client.is_connected() is True:
                    return "Tuya"
        return "Tuya-Cache"

    def snapshot(source, device=None):
        data = {"source": source}
        if device is not None and device.online is True:
            data.update(values(device.status))
            if last_push:
                data["push"] = last_push
        return data

    def retry(reason):
        coordinator.failures += 1
        delay = min(30, 2 ** min(5, coordinator.failures)) if coordinator.listen else 30
        coordinator.update_interval = timedelta(seconds=delay)
        coordinator.errors.append([int(time.monotonic() - started), reason, delay])
        return delay

    async def fetch():
        nonlocal last_lan
        device = find(hass)
        if device is None or device.id != target:
            await hass.async_add_executor_job(stream.close)
            retry("Tuya-Zuordnung fehlt")
            return {"source": "Tuya-Zuordnung fehlt", "receiver": "Wartet auf Tuya"}
        reason = "LAN deaktiviert"
        if lan:
            if host_for(device) != host or not host:
                reason = "IP prüfen"
            elif not contract(device):
                reason = "Profil geändert"
            elif any(
                x in hass.config.components
                for x in ("tuya_local", "localtuya", "nova_migration", "nova_l6")
            ):
                reason = "Anderer LAN-Adapter aktiv"
            elif logging.getLogger("tinytuya").isEnabledFor(logging.DEBUG):
                reason = "Debug aktiv"
            elif (
                not isinstance(getattr(device, "local_key", None), str)
                or len(device.local_key.encode()) != 16
            ):
                reason = "Kein LAN-Zugang im SDK"
            else:
                try:
                    previous = stream.trace.updated
                    async with asyncio.timeout(14):
                        data, ids, updated = await hass.async_add_executor_job(
                            stream.read, device, host, coordinator.listen
                        )
                    if find(hass) is not device:
                        await hass.async_add_executor_job(stream.close)
                        retry("Zuordnung geändert")
                        return {
                            "source": "Tuya-Zuordnung geändert",
                            "receiver": "Wartet auf Tuya",
                        }
                    stream.extras.reports.publish(hass, entry.entry_id)
                    for key, value in data["profil"].items():
                        if coordinator.profile.get(key) != value:
                            coordinator.changes.append(
                                [int(time.monotonic() - started), key, value]
                            )
                            coordinator.profile[key] = value
                    await coordinator.history.observe(data, stream.trace, previous)
                    if updated:
                        last_lan = datetime.now(timezone.utc)
                    result = {
                        "source": "LAN"
                        if "mode" in data
                        else "LAN ohne bekannten Modus",
                        "dp": ids,
                        **data,
                    }
                    if (
                        "mode" not in data
                        and cloud_source(device) == "Tuya"
                        and "mode" in values(device.status)
                    ):
                        result["source"] = "LAN + Tuya-Modus"
                        result["mode"] = device.status["mode"]
                    coordinator.failures = 0
                    coordinator.update_interval = timedelta(
                        seconds=2 if coordinator.listen else 30
                    )
                    result["receiver"] = (
                        "Dauerempfang aktiv"
                        if coordinator.listen
                        else "Abfrage alle 30 s"
                    )
                    result["trace_update"] = stream.trace.updated
                    result["received"] = last_lan
                    if last_push:
                        result["push"] = last_push
                    return result
                except TimeoutError:
                    reason = "Zeitüberschreitung"
                except OSError:
                    reason = "Verbindung unterbrochen"
                except InvalidReply as exc:
                    reason = str(exc)
                except ValueError:
                    reason = "Keine gültige LAN-Antwort"
                except Exception:
                    reason = "LAN-Abruf fehlgeschlagen"
        if stream.client is not None:
            await hass.async_add_executor_job(stream.close)
        result = snapshot(cloud_source(device) + " · " + reason, device)
        if lan:
            delay = retry(reason)
            result["receiver"] = f"Neuer Versuch nach {delay} s"
        else:
            result["receiver"] = "LAN deaktiviert"
        if last_lan:
            result["received"] = last_lan
        return result

    coordinator = DataUpdateCoordinator(
        hass,
        LOG,
        config_entry=entry,
        name=DOMAIN,
        update_method=fetch,
        update_interval=timedelta(seconds=30),
        always_update=False,
    )
    coordinator.listen = bool(lan and entry.options.get("listen", False))
    coordinator.history = History(hass, entry)
    await coordinator.history.load()
    coordinator.stream = stream
    coordinator.part_push = {}
    if lan:
        from .supplies import valid
        for n, code in ((119, "side_brush_time"), (120, "main_brush_time"), (121, "filter_time")):
            raw = dev.status.get(code)
            if valid(n, raw):
                coordinator.part_push[n] = {"raw": raw, "utc": "", "source": "Tuya-Cache · Stand unbekannt"}
    from .control import Control

    coordinator.control = Control(hass, coordinator, entry, target)
    coordinator.errors = deque(maxlen=20)
    coordinator.dust_updates = deque(maxlen=12)
    coordinator.failures = 0
    started = time.monotonic()
    coordinator.profile = {}
    coordinator.changes = deque(maxlen=1200)
    entry.runtime_data = coordinator
    from .cloud_maps import CloudMaps

    coordinator.cloud_maps = CloudMaps(hass, entry, target)

    @callback
    def push(properties, timestamps):
        nonlocal last_push
        device = find(hass)
        if device is None or device.id != target:
            return
        if properties:
            last_push = datetime.now(timezone.utc)
            if lan:
                from .supplies import valid
                for n, code in ((119, "side_brush_time"), (120, "main_brush_time"), (121, "filter_time")):
                    raw = device.status.get(code)
                    if code in properties and valid(n, raw):
                        coordinator.part_push[n] = {"raw": raw, "utc": last_push.isoformat(timespec="seconds"),
                                                    "source": "Tuya-Push"}
            if "dust_collection" in properties:
                signal = device.status.get("dust_collection")
                if type(signal) is bool:
                    coordinator.dust_updates.append(
                        [last_push.isoformat(timespec="seconds"), signal]
                    )
        current = coordinator.data or {}
        if current.get("source", "").startswith("LAN"):
            fresh = current.copy()
            if last_push:
                fresh["push"] = last_push
            if current["source"] in ("LAN + Tuya-Modus", "LAN ohne bekannten Modus"):
                fresh.pop("mode", None)
                fresh["source"] = "LAN ohne bekannten Modus"
                if cloud_source(device) == "Tuya" and "mode" in values(device.status):
                    fresh.update(mode=device.status["mode"], source="LAN + Tuya-Modus")
        else:
            fresh = snapshot(
                cloud_source(device)
                + " · "
                + current.get("source", "").split(" · ")[-1],
                device,
            )
            fresh["receiver"] = current.get("receiver")
            if last_lan:
                fresh["received"] = last_lan
        # Push must not delay the next LAN poll.
        coordinator.data = fresh
        coordinator.async_update_listeners()

    await coordinator.async_config_entry_first_refresh()
    entry.async_on_unload(
        async_dispatcher_connect(hass, f"{TUYA_HA_SIGNAL_UPDATE_ENTITY}_{target}", push)
    )
    from .cleanup import migrate

    migrate(hass, entry)
    from homeassistant.helpers import device_registry as dr

    devices = dr.async_get(hass)
    robot = devices.async_get_device_by_identifier((DOMAIN, "l6"), entry.entry_id)
    if (
        robot
        and entry.entry_id == robot.config_entry_id
        and robot.configuration_url == "homeassistant://nova-l6"
    ):
        devices.async_update_device(robot.id, configuration_url=None)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.cloud_maps.start()
    if lan:
        from .ui import async_register
        await async_register(hass)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    from homeassistant.helpers.storage import Store

    from .dock_guard import guard_store
    from .history import store_for

    await Store(
        hass, 1, DOMAIN + ".learned." + entry.entry_id, private=True
    ).async_remove()
    await store_for(hass, entry).async_remove()
    await guard_store(hass, entry).async_remove()


async def async_setup(hass, config):
    """Register cache access and supervised single-room cleaning."""
    import voluptuous as vol
    from homeassistant.core import SupportsResponse
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.service import async_register_admin_service

    from .parts import PARTS, mark_part, parts
    from .reports import firmware
    from .sensor import problem

    def coordinator():
        entries = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.state.value == "loaded"
        ]
        if len(entries) != 1:
            raise HomeAssistantError("L6 Pro ist nicht geladen.")
        return entries[0].runtime_data

    async def drive_hold(call):
        if not call.context.user_id:
            raise HomeAssistantError("Manuelle Bedienung erforderlich.")
        await coordinator().control.drive.hold(
            call.context.user_id, call.data["token"], call.data["action"]
        )

    async_register_admin_service(
        hass, DOMAIN, "drive_hold", drive_hold,
        schema=vol.Schema({
            vol.Required("token"): vol.All(str, vol.Match(r"^[0-9a-f]{24}$")),
            vol.Required("action"): vol.In(["forward", "backward", "left", "right", "renew", "release"]),
        }),
    )

    async def clean_room(call):
        if not call.context.user_id or call.data["confirm"] is not True:
            raise HomeAssistantError(
                "Manuelle Bestätigung als Administrator erforderlich."
            )
        c = coordinator()
        await c.control.execute("Raum", (call.data["map_ref"], call.data["room_id"]))

    async def start_from_dock(call):
        await coordinator().control.execute("Zeitstart")

    async def mark(call):
        mark_part(hass, coordinator(), call.data["part"], call.data.get("remaining_hours"))

    async def refresh_map(call):
        from .cloud_maps import LIVE

        maps = coordinator().cloud_maps
        if maps.config:
            await maps.refresh(LIVE, force_catalog=True)
        return {
            "status": maps.status,
            "live_status": maps.live_status,
            "record_count": len(maps.listing),
        }

    async_register_admin_service(
        hass,
        DOMAIN,
        "refresh_map",
        refresh_map,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )

    async def read(call):
        c = coordinator()
        report = c.stream.extras.reports.private()
        report["landmark_alignment"] = bool(
            c.stream.trace.reference and c.stream.trace.reference.adjusted
        )
        report["local_reference"] = c.stream.trace.reference_state()
        report["reference_zones"] = (
            c.stream.trace.reference.zone_source if c.stream.trace.reference else None
        )
        report["cloud_map"] = {
            "automatic": False,
            "manual_refreshes": c.cloud_maps.requests,
            "status": c.cloud_maps.status,
            "live_status": c.cloud_maps.live_status,
            "record_count": len(c.cloud_maps.listing),
            "filename_matches": sum(
                k.startswith("Dateitreffer") for k in c.cloud_maps.listing
            ),
        }
        dev = find(hass)
        report["tuya_cached_device_info"] = (
            firmware(dev.status.get("device_info"))
            if dev and dev.id == c.control.target
            else {}
        )
        report["fault_changes"] = [
            {**r, "hint": problem({"fault": r["code"]})}
            for r in report["fault_changes"]
        ]
        with_ref = (
            c.stream.rooms.options()
            if c.control.ready and c.data.get("fault") == 0
            else None
        )
        report["local_part_usage"] = parts(c)
        report["quiet_hours_switch"] = c.data.get("quiet_signal")
        report["room_test"] = with_ref
        report["recent_runs"] = list(c.history.recent)
        report["last_cleaning"] = dict(c.history.last)
        return report

    async_register_admin_service(
        hass,
        DOMAIN,
        "mark_part_serviced",
        mark,
        schema=vol.Schema({vol.Required("part"): vol.In(PARTS), vol.Optional("remaining_hours"): vol.Any(int, float)}),
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        "clean_room",
        clean_room,
        schema=vol.Schema(
            {
                vol.Required("map_ref"): vol.All(str, vol.Match(r"^[0-9a-f]{8}$")),
                vol.Required("room_id"): vol.All(int, vol.Range(min=1, max=2147483647)),
                vol.Required("confirm"): bool,
            }
        ),
    )
    async_register_admin_service(hass, DOMAIN, "start_from_dock", start_from_dock)
    async_register_admin_service(
        hass, DOMAIN, "read_robot_data", read, supports_response=SupportsResponse.ONLY
    )
    return True

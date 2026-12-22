"""Allowlisted local control with per-field verification."""

import asyncio
import logging
import time
from collections import deque
from datetime import datetime, timezone

from homeassistant.exceptions import HomeAssistantError

from .supplies import CLEAR, RESET, REQUEST
from .dock_guard import reserve
from .extras import PULSES, supported
from .history import ACTIVE, CHARGING
from .model import contract, find, host_for
from .settings import SETTINGS, reported

PAUSED = {"pause", "paused"}
RETURNING = {"tocharge", "goto_charge"}
# Observed local protocol on this robot. No generic DP write or cloud fallback.
SPOT = "Fleckenreinigung"
SPOT_STATES = {"idle", "standby", "remotectl"} | PAUSED
ACTIONS = {
    SPOT: (104, "curpointing", SPOT_STATES, {"curpointing"}),
    "Raum": (127, None, CHARGING, {"selectroom"}),
    "Zeitstart": (104, "smart", CHARGING, ACTIVE),
    "Start": (104, "smart", CHARGING | {"idle", "standby"}, ACTIVE),
    "Pause": (102, True, ACTIVE | RETURNING, PAUSED),
    "Fortsetzen": (102, False, PAUSED, ACTIVE | RETURNING),
    "Station": (
        104,
        "backcharge",
        ACTIVE | PAUSED | {"idle", "standby", "remotectl"},
        RETURNING | CHARGING,
    ),
}
for name, (dp, value, states, _, _) in PULSES.items():
    ACTIONS[name] = (dp, value, states, set())
FIELDS = {}
for key, (dp, label, _, choices) in SETTINGS.items():
    for option, value in choices.items():
        name = label + " " + option
        ACTIONS[name] = (
            dp,
            value,
            ACTIVE | CHARGING | PAUSED | {"idle", "standby"},
            {reported(value)},
        )
        FIELDS[name] = key
DELAYS = (0.6, 1, 1.5, 2, 2, 2, 2)


class Control:
    def __init__(self, hass, c, entry, target):
        self.hass, self.c, self.entry, self.target = hass, c, entry, target
        self.enabled = bool(c.listen and entry.options.get("restore_control", False))
        self.busy = False
        self.experimental = False
        from .drive import Drive

        self.drive = Drive(self)
        self.selection = None
        self.reset_token = None
        self.reset_timer = None
        self.cooldown = {}
        self.room_request = None
        self.log = deque(maxlen=32)

    def clear_part(self):
        if self.reset_timer:
            self.reset_timer.cancel()
            self.reset_timer = None
        self.selection = None
        self.c.async_update_listeners()

    def reset_choice(self):
        if (
            self.selection
            and time.monotonic() < self.selection[1]
            and self.pulse_ready("Reset " + self.selection[0])
        ):
            return self.selection[0]
        return CLEAR

    def choose_part(self, name):
        self.clear_part()
        if name == CLEAR:
            return
        action = "Reset " + name
        if action not in RESET or self.busy or not self.pulse_ready(action):
            raise HomeAssistantError(
                "Erst nach dem Austausch an der Ladestation auswählen."
            )
        self.selection = (name, time.monotonic() + 45)
        self.reset_timer = asyncio.get_running_loop().call_later(45, self.clear_part)
        self.c.async_update_listeners()

    async def confirm_part(self):
        choice = self.reset_choice()
        self.clear_part()
        if choice == CLEAR or self.busy:
            raise HomeAssistantError("Kein ausgetauschtes Teil ausgewählt.")
        self.reset_token = "Reset " + choice
        try:
            await self.execute(self.reset_token)
        finally:
            self.reset_token = None

    @property
    def ready(self):
        c = self.c
        return (
            self.enabled
            and c.listen
            and c.last_update_success
            and c.data.get("receiver") == "Dauerempfang aktiv"
            and c.data.get("source", "").startswith("LAN")
        )

    def can_set(self, key):
        data = self.c.data or {}
        label = SETTINGS[key][1]
        example = next(iter(SETTINGS[key][3]))
        return (
            self.ready
            and data.get("fault") == 0
            and data.get(key) is not None
            and data.get("state_code") in ACTIONS[label + " " + example][2]
        )

    def can_spot(self):
        data = self.c.data or {}
        return (self.ready and not self.busy and not self.drive.failed
                and data.get("fault") == 0 and data.get("state_code") in SPOT_STATES)

    def pulse_ready(self, action):
        return (
            self.ready
            and (action != "Wartung" or self.experimental)
            and self.c.data.get("fault") == 0
            and self.c.data.get("state_code") in PULSES[action][2]
            and supported(find(self.hass), action)
        )

    def _send(self, dev, action, state, deadline):
        stream = self.c.stream
        # Do not queue a movement behind a reconnect or a slow read.
        if not stream.lock.acquire(timeout=0.5):
            return False
        try:
            client = stream.client
            dp, value, allowed, _ = ACTIONS[action]
            now = time.monotonic()
            at, _, info = stream.records.get(105, (0, None, {}))
            if (
                action in PULSES
                or action in ("Raum", "Zeitstart", SPOT)
                or FIELDS.get(action)
                in (
                    "y_signal",
                    "empty_frequency",
                    "mop_only",
                    "custom_rooms",
                )
            ):
                fault_at, _, fault = stream.records.get(122, (0, None, {}))
                if now - fault_at > 10 or fault.get("fault") != 0:
                    return False
                if action == SPOT and (self.drive.failed or dev.local_strategy.get(104, {}).get("status_code") not in (None, "clean_mode")):
                    return False
                field = FIELDS.get(action)
                if field in ("empty_frequency", "mop_only", "custom_rooms"):
                    stamp, _, values = stream.records.get(dp, (0, None, {}))
                    code = {
                        136: "dust_collection_num",
                        141: "only_mop_mode",
                        144: "room_mode_switch",
                    }[dp]
                    if (
                        now - stamp > 10
                        or field not in values
                        or dev.local_strategy.get(dp, {}).get("status_code")
                        not in (None, code)
                    ):
                        return False
                if FIELDS.get(action) == "y_signal":
                    observed, _, signal = stream.records.get(139, (0, None, {}))
                    if now - observed > 10 or signal.get("y_signal") not in (
                        "Ein",
                        "Aus",
                    ):
                        return False
            if (
                stream.closed
                or (
                    action in PULSES
                    and (
                        (action == "Wartung" and not self.experimental)
                        or not supported(dev, action)
                    )
                )
                or not self.enabled
                or not self.c.listen
                or now > deadline
                or not client
                or not client.socket
                or client.id != self.target
                or client.address != self.entry.data["host"]
                or client.local_key != dev.local_key.encode()
                or logging.getLogger("tinytuya").isEnabledFor(logging.DEBUG)
                or state not in allowed
                or info.get("state_code") != state
                or now - at > 10
            ):
                return False
            if action == "Zeitstart":
                quiet_at, _, quiet = stream.records.get(113, (0, None, {}))
                if (
                    now - quiet_at > 10
                    or quiet.get("quiet_signal") != "Aus"
                    or not self.ready
                ):
                    return False
                if self.has_robot_timer():
                    return False
            if action == "Raum":
                req = self.room_request
                if (
                    not req
                    or not self.ready
                    or 127 in dev.local_strategy
                    and dev.local_strategy[127].get("status_code")
                    not in (None, "complex_comm")
                ):
                    return False
                built = stream.rooms.consume(*req)
                if built is None:
                    return False
                value, self.sent_map = built
                self.sent_at = now
            reply = client.set_value(dp, value, nowait=True)
            if isinstance(reply, dict) and "Err" in reply:
                raise OSError
            return True
        finally:
            stream.lock.release()

    def has_robot_timer(self):
        reports = self.c.stream.extras.reports
        windows = getattr(reports, "last_windows", None) or {}
        if reports.timer_seen or any(r.get("active_raw") is not False for r in windows.get("entries", [])):
            return True
        report = self.c.stream.extras.reports.clock
        return bool(
            report
            and any(row["kind"] == "cleaning" for row in report.get("entries") or [])
        )

    async def configure(self, key, option):
        if key not in SETTINGS or option not in SETTINGS[key][3]:
            raise HomeAssistantError("Unbekannte Einstellung.")
        await self.execute(SETTINGS[key][1] + " " + option)

    async def execute(self, request, room_request=None):
        c = self.c
        if request == SPOT and not self.can_spot():
            raise HomeAssistantError("Fleckenreinigung erst nach dem Anhalten und abseits der Station starten.")
        if request in RESET and self.reset_token != request:
            raise HomeAssistantError("Bestätigung für den Gerätezähler fehlt.")
        if self.busy or not self.ready:
            raise HomeAssistantError(
                "Steuerung gesperrt, LAN nicht bereit oder ein Befehl läuft noch."
            )
        self.busy = True
        if self.selection:
            self.clear_part()
        self.room_request = room_request
        c.async_update_listeners()
        state = c.data.get("state_code")
        action = "Fortsetzen" if request == "Start" and state in PAUSED else request
        field = FIELDS.get(action, "state_code")
        row = {
            "feld": field,
            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "aktion": action,
            "vorher": c.data.get(field),
            "ergebnis": "Gesperrt",
        }
        self.log.append(row)
        if action == "Verbrauch abfragen":
            self.supply_result = row
        try:
            _, _, allowed, expected = ACTIONS[action]
            if state not in allowed:
                raise HomeAssistantError("Aktion im aktuellen Zustand nicht möglich.")
            # Force an ordinary read via the coordinator so telemetry is not lost.
            c.stream.poll = 0
            await c.async_refresh()
            dev = find(self.hass)
            if (
                not self.ready
                or c.data.get("state_code") != state
                or not dev
                or dev.id != self.target
                or host_for(dev) != self.entry.data["host"]
                or not contract(dev)
                or not self.entry.data["lan"]
                or (
                    action in ("Start", "Fortsetzen", "Raum", "Zeitstart", SPOT)
                    and c.data.get("fault") != 0
                )
            ):
                raise HomeAssistantError(
                    "LAN-Status, Fehlercode oder Gerätezuordnung prüfen."
                )
            if action in PULSES:
                if not self.pulse_ready(action):
                    raise HomeAssistantError("Aktion gesperrt oder Gerät nicht bereit.")
                if time.monotonic() < self.cooldown.get(action, 0):
                    raise HomeAssistantError("Wartezeit aktiv. Nicht erneut drücken.")
                self.cooldown[action] = time.monotonic() + PULSES[action][4]
                row["feld"] = "dp_" + str(PULSES[action][0])
                after = c.stream.extras.sequence
                previous_push = dict(getattr(c, "part_push", {}))
                if action in REQUEST:
                    baseline = (c.stream.lan_map, c.stream.trace.updated)
                    for k in REQUEST:
                        self.cooldown[k] = self.cooldown[action]
            if field != "state_code":
                if c.data.get("fault") != 0 or c.data.get(field) is None:
                    raise HomeAssistantError(
                        "Gerätefehler oder fehlende Rückmeldung der Einstellung."
                    )
                if c.data[field] in expected:
                    row["ergebnis"] = "Bereits eingestellt"
                    return
            if action == "Zeitstart":
                if self.has_robot_timer() or c.data.get("quiet_signal") != "Aus":
                    raise HomeAssistantError(
                        "Gerätezeitplan gemeldet oder Ruhezeiten nicht sicher aus."
                    )
                if time.monotonic() < self.cooldown.get(action, 0):
                    raise HomeAssistantError("Zeitstart wurde bereits angefordert.")
                await reserve(self.hass, self.entry)
                self.cooldown[action] = time.monotonic() + 60
            if action == "Raum":
                if not room_request or time.monotonic() < self.cooldown.get(action, 0):
                    raise HomeAssistantError("Raumauftrag fehlt oder Wartezeit aktiv.")
                self.cooldown[action] = time.monotonic() + 30
            row["ergebnis"] = "Übertragung unklar"
            sent = await self.hass.async_add_executor_job(
                self._send, dev, action, state, time.monotonic() + 2
            )
            if not sent:
                row["ergebnis"] = "Gesperrt"
                if action == "Raum":
                    raise HomeAssistantError(
                        "Kein Start. Kartenreferenz, Raum und LAN-Verbindung prüfen."
                    )
                raise HomeAssistantError(
                    "Keine frische LAN-Verbindung. Kein Befehl gesendet."
                )
            if action in PULSES:
                row["ergebnis"] = "Gesendet, Wirkung offen"
                for attempt, delay in enumerate(DELAYS[:3]):
                    if action == "Verbrauch abfragen" and attempt == 1 and self.ready:
                        missing = [n for n in (119, 120, 121) if c.stream.extras.samples.get(n, 0) <= after]
                        if missing:
                            await self.hass.async_add_executor_job(c.stream.query_parts, missing)
                    if action == "Verbrauch abfragen" and attempt == 2:
                        c.stream.poll = 0
                    await asyncio.sleep(delay)
                    if not self.ready:
                        break
                    await c.async_refresh()
                    if action in REQUEST:
                        got_map = c.stream.lan_map is not baseline[0]
                        got_path = c.stream.trace.updated != baseline[1]
                        if got_map or got_path:
                            row["ergebnis"] = (
                                "Karte und Fahrspur"
                                if got_map and got_path
                                else "Karte"
                                if got_map
                                else "Fahrspur"
                            ) + " empfangen"
                        continue
                    result = c.stream.extras.feedback(action, after)
                    if result and action != "Verbrauch abfragen":
                        row["ergebnis"] = result
                        break
                if action in REQUEST and row["ergebnis"] == "Gesendet, Wirkung offen":
                    row["ergebnis"] = "Keine neue Karte oder Fahrspur im Prüfzeitraum"
                if action == "Verbrauch abfragen":
                    received = sum(
                        c.stream.extras.samples.get(n, 0) > after or
                        getattr(c, "part_push", {}).get(n) is not previous_push.get(n)
                        for n in (119, 120, 121)
                    )
                    row["ergebnis"] = (f"{received} von 3 Zählern im Prüfzeitraum" if received
                                       else "0 von 3. Keine neuen Zählerwerte empfangen. Vorhandene Werte bleiben erhalten.")
                if action in RESET and row["ergebnis"] == "Gesendet, Wirkung offen":
                    raise HomeAssistantError(
                        "Reset gesendet, Maximalwert nicht bestätigt. In Smart Life prüfen, nicht wiederholen."
                    )
                return
            row["ergebnis"] = "Nicht bestätigt"
            for i, delay in enumerate(DELAYS):
                await asyncio.sleep(delay)
                if not self.ready:
                    break
                if i in (1, 4):
                    c.stream.poll = 0
                await c.async_refresh()
                if not self.ready:
                    break
                observed = c.data.get(field)
                row["danach"] = observed
                if observed in expected:
                    if action == "Raum":
                        reply = c.stream.rooms.request
                        if (
                            not reply
                            or reply[2] < self.sent_at
                            or reply[0] != self.sent_map
                            or reply[1] != [room_request[1]]
                        ):
                            row["ergebnis"] = (
                                "Raumreinigung beobachtet, Raum unbestätigt"
                            )
                            continue
                    row["ergebnis"] = "Zielzustand beobachtet"
                    return
                if c.data.get("state_code") in ("fault", "error"):
                    break
            if action == "Raum":
                raise HomeAssistantError(
                    "Raumauftrag unbestätigt. Am Gerät prüfen und nicht erneut starten."
                )
            raise HomeAssistantError(
                "Zielzustand nicht bestätigt. Bitte am Roboter prüfen. Keine Wiederholung."
            )
        except HomeAssistantError:
            raise
        except Exception:
            raise HomeAssistantError(
                "LAN-Befehl unklar. Zustand am Roboter prüfen."
            ) from None
        finally:
            self.room_request = None
            self.busy = False
            c.async_update_listeners()

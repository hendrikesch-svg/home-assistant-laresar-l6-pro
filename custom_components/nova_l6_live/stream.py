"""One shared socket, filtered reports. No raw history."""

import base64
import json
import logging
import select
import threading
import time
from collections import deque
from datetime import datetime, timezone

import tinytuya

from .extras import Observations
from .history import ACTIVE, CHARGING
from .l6 import parse
from .map_reports import describe_packet
from .model import FIELDS, matches, values
from .rooms import Rooms
from .trace import Trace

WORDS = frozenset(
    "standby smart smart_clean cleaning charging charge_done chargego goto_charge paused pause sleep error idle docked returning wall_clean spot_clean auto normal strong gentle low high middle off on".split()
)
PRIVATE = {106, 108, 109, 132}
COUNTERS = {116, 117, 118}


def describe(n, v):
    parsed = parse(n, v)
    if parsed:
        return str(next(iter(parsed.values())))
    if n in PRIVATE:
        return "geschützt"
    if type(v) is bool:
        return str(v).lower()
    if type(v) is int:
        return str(v) if n in COUNTERS or 0 <= v <= 100 else "Zahl"
    if not isinstance(v, str):
        return "sonstig"
    if not v:
        return "leer"
    if v in WORDS:
        return v
    if len(v) > 65536:
        return "Langdaten"
    try:
        raw = v if v.lstrip().startswith("{") else base64.b64decode(v, validate=True)
        obj = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return "Text/Binär"
    if not isinstance(obj, dict):
        return "Text/Binär"
    code = obj.get("infoType")
    if type(code) is int and 21000 <= code <= 21999:
        return "Typ " + str(code)
    return "Objekt"


class InvalidReply(ValueError):
    """Fixed labels only. Never include a device payload."""


class Stream:
    def __init__(self):
        self.lock = threading.Lock()
        self.closed = False
        self.trace = Trace()
        self.lan_map = None
        self.template = None
        self.docked_at = None
        self.started_at = None
        self.path_at = None
        self.rooms = Rooms(self.trace)
        self.extras = Observations()
        self.events = deque(maxlen=200)
        self.hints = deque(maxlen=32)
        self.map_aliases = {}
        self.observed = {}
        self.partial_frames = 0
        self.partial_fields = deque(maxlen=12)
        self.polls = self.frames = self.ticks = 0
        self.reset()

    def reset(self):
        client = getattr(self, "client", None)
        self.client = None
        self.rooms.reset()
        self.docked_at = self.started_at = self.path_at = None
        self.records = {}
        self.poll = self.beat = 0
        if client:
            client.close()

    def close(self):
        with self.lock:
            self.reset()

    def stop(self):
        self.closed = True
        self.close()

    def merge(self, dps, now):
        had_points = bool(self.trace.points)
        previous = (self.trace.paths, self.trace.resets)
        for k, v in dps.items():
            if not (
                isinstance(k, str) and k.isascii() and k.isdigit() and 1 <= len(k) <= 3
            ):
                continue
            n = int(k)
            if n in (123, 124, 127):
                from .supplies import accept_map

                accept_map(self, v)
            if n == 123:
                old_path = (self.trace.paths, self.trace.resets)
                previous_update = self.trace.updated
                self.trace.ingest(v)
                if self.trace.updated != previous_update:
                    self.rooms.last_point_at = time.monotonic()
                if old_path != (self.trace.paths, self.trace.resets):
                    self.rooms.path_changed()
            if n == 127:
                self.rooms.observe(v)
            info = values({FIELDS[n]: v}) if n in FIELDS else {}
            info.update(parse(n, v))
            if n == 105:
                self.rooms.state_changed(info.get("state_code"))
            if n == 5 and isinstance(v, str) and v in WORDS:
                info["dp5"] = v
            if n == 6 and type(v) is int and 0 <= v <= 100:
                info["dp6"] = v
            if n == 110 and type(v) is int and -2147483648 <= v <= 2147483647:
                info["dp110"] = v
            if n in (127, 128, 133, 136):
                fields = hints(v, self.map_aliases)
                if n == 127:
                    meta = describe_packet(v, self.map_aliases)
                    if meta:
                        self.extras.reports.map_reports.append(meta)
                if fields and self.observed.get(("hint", n)) != fields:
                    self.observed[("hint", n)] = fields
                    self.hints.append(
                        [
                            datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            n,
                            list(fields),
                        ]
                    )
            if n in (
                105,
                122,
                127,
                135,
                118,
                102,
                104,
                109,
                110,
                113,
                114,
                134,
                137,
                139,
                136,
                141,
                144,
                142,
            ):
                value = describe(n, v)
                if self.observed.get(n) != value:
                    self.events.append(
                        [
                            datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            n,
                            value,
                        ]
                    )
                    self.observed[n] = value
            description = describe(n, v)
            self.extras.add(n, v, description)
            self.records[n] = (now, description, info)

        if self.trace.reference is not None:
            if self.template is None:
                self.template = self.trace.reference
            if "127" in dps:
                reports = self.extras.reports
                if self.template.area_ids and reports.rooms and reports.maps.working:
                    expected = {
                        k: name
                        for k, (name, _, _) in zip(
                            self.template.area_ids, self.template.names
                        )
                    }
                    actual = {r["id"]: r.get("name") for r in reports.rooms["entries"]}
                    if actual and all(actual.values()):
                        self.trace.room_conflict = actual != expected
                self.trace.reference = self.template.snapshot(reports)
                self.trace.zone_update = datetime.now(timezone.utc)
            self.match_departure(
                dps,
                now,
                not had_points or previous != (self.trace.paths, self.trace.resets),
            )

    def match_departure(self, dps, now, new_path):
        """Require observed charging followed by cleaning near the start of this path."""
        if new_path:
            self.path_at = now if self.trace.points else None
            self.trace.departure = False
        state = dps.get("105")
        if type(dps.get("122")) is int and dps["122"] & 1048576:
            self.docked_at = self.started_at = self.path_at = None
            self.trace.departure = False
            self.trace.zone_update = datetime.now(timezone.utc)
            return
        if isinstance(state, str) and state in CHARGING:
            self.docked_at = now
            self.path_at = None
            self.started_at = None
        elif isinstance(state, str) and state in ACTIVE:
            if self.docked_at is not None and 0 <= now - self.docked_at <= 120:
                self.started_at = now
            self.docked_at = None
        if (
            self.started_at is not None
            and self.path_at is not None
            and abs(self.started_at - self.path_at) <= 45
        ):
            self.trace.departure = True
            self.started_at = self.path_at = None
            self.trace.zone_update = datetime.now(timezone.utc)

    def query_parts(self, missing):
        """One targeted, read-only Tuya update request after gettime."""
        with self.lock:
            if self.closed or not self.client or not self.client.socket:
                return
            if logging.getLogger("tinytuya").isEnabledFor(logging.DEBUG):
                return
            try:
                self.client.updatedps(index=missing, nowait=True)
            except (OSError, ValueError, TypeError, AttributeError):
                return

    @staticmethod
    def _receive(client):
        # A heartbeat ACK can be empty. Never wait for another frame on an ACK.
        retry = client.retry
        try:
            client.set_retry(False)
            return client.receive()
        finally:
            client.set_retry(retry)

    @staticmethod
    def _check_sender(reply, target):
        if not isinstance(reply, dict) or "Err" in reply:
            raise InvalidReply("Ungültige LAN-Antwort")
        if any(reply.get(k) not in (None, "", target) for k in ("devId", "gwId")):
            raise InvalidReply("Abweichende LAN-Gerätekennung")

    def _status(self, client, target, listen):
        """Keep unsolicited reports in order. Only a full valid frame can authorize a poll."""
        reply = client.status()
        deadline = time.monotonic() + 1.2
        pending = []
        required = {"101", "102", "105", "106", "122", "139"}
        for _ in range(24):
            if reply is not None:
                self._check_sender(reply, target)
                dps = reply.get("dps")
                if isinstance(dps, dict) and dps:
                    if matches(reply, target):
                        for frame in pending:
                            self.merge(frame, time.monotonic())
                            self.frames += 1
                        self.merge(dps, time.monotonic())
                        return
                    if required.issubset(dps):
                        raise InvalidReply("LAN-Geräteprofil stimmt nicht überein")
                    self.partial_frames += 1
                    self.partial_fields.append(sorted(
                        int(k) for k in dps
                        if isinstance(k, str) and k.isascii() and k.isdigit() and len(k) <= 3
                    )[:40])
                    pending.append(dps)
            remaining = deadline - time.monotonic()
            if not listen or not client.socket or remaining <= 0:
                break
            if not select.select([client.socket], [], [], remaining)[0]:
                break
            reply = self._receive(client)
        raise InvalidReply("Keine vollständige LAN-Statusantwort")

    def read(self, dev, host, listen):
        with self.lock:
            if self.closed or logging.getLogger("tinytuya").isEnabledFor(logging.DEBUG):
                raise ValueError
            try:
                if (
                    not listen
                    or not self.client
                    or self.client.id != dev.id
                    or self.client.local_key != dev.local_key.encode()
                ):
                    self.reset()
                    self.client = tinytuya.Device(
                        dev.id,
                        host,
                        dev.local_key,
                        version=3.3,
                        connection_timeout=4,
                        connection_retry_limit=1,
                        send_retry_limit=0,
                        persist=listen,
                    )
                c = self.client
                now = time.monotonic()
                updated = False
                if not self.poll or now - self.poll >= 30:
                    self._status(c, dev.id, listen)
                    now = time.monotonic()
                    updated = True
                    self.polls += 1
                    self.poll = self.beat = now
                if listen:
                    self.ticks += 1
                    if now - self.beat >= 8:
                        c.heartbeat(nowait=True)
                        self.beat = now
                    # Drain short bursts with a bounded work budget.
                    deadline = time.monotonic() + 0.3
                    for _ in range(32):
                        if time.monotonic() >= deadline:
                            break
                        if not c.socket:
                            raise InvalidReply("LAN-Socket geschlossen")
                        if not select.select([c.socket], [], [], 0)[0]:
                            break
                        reply = self._receive(c)
                        if reply is None:
                            continue
                        self._check_sender(reply, dev.id)
                        if isinstance(reply.get("dps"), dict) and reply["dps"]:
                            self.frames += 1
                            self.merge(reply["dps"], now)
                            updated = True
                self.records = {
                    k: r for k, r in self.records.items() if now - r[0] < 75
                }
                if not self.records:
                    raise InvalidReply("Keine aktuellen LAN-Daten")
                result = {
                    "profil": {f"dp_{k}": v[1] for k, v in sorted(self.records.items())}
                }
                for _, _, info in self.records.values():
                    result.update(info)
                return result, sorted(self.records), updated
            except Exception:
                self.reset()
                raise
            finally:
                if not listen:
                    self.reset()


def hints(value, aliases=None):
    """Report only known field names without schedule values."""
    if not isinstance(value, str) or len(value) > 65536:
        return ()
    try:
        obj = json.loads(
            value
            if value.lstrip().startswith("{")
            else base64.b64decode(value, validate=True)
        )
    except (ValueError, TypeError, RecursionError):
        return ()
    found = set()
    todo = [obj]
    for _ in range(128):
        if not todo:
            break
        row = todo.pop()
        if isinstance(row, list):
            todo.extend(row[:16])
        if not isinstance(row, dict):
            continue
        if "hour" in row and "minute" in row:
            found.add("time_fields")
        for k, v in row.items():
            name = k.lower()
            if (
                aliases is not None
                and name in ("mapid", "map_id")
                and type(v) in (str, int)
                and 0 < len(str(v)) <= 100
            ):
                if str(v) in aliases or len(aliases) < 32:
                    label = aliases.setdefault(str(v), len(aliases) + 1)
                    found.add("Kartenkennung " + str(label))
            if name in (
                "mapid",
                "map_id",
                "roomid",
                "room_id",
                "roomlist",
                "timer",
                "timers",
                "schedule",
                "schedules",
                "timelist",
                "week",
                "weekdays",
                "repeat",
            ):
                found.add(name)
            if name in ("time", "starttime", "start_time", "cleantime", "timertime"):
                found.add("time_fields")
            if isinstance(v, (list, dict)) and len(todo) < 128:
                todo.append(v)
    return tuple(sorted(found))

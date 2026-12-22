"""Bounded local snapshots. Never send queries or export locations in diagnostics."""

import base64
import json
import re
from collections import deque
from datetime import datetime, timezone

from .mapping import MapState, map_edit, positive_id, selected, zone_list
from .restrictions import ZoneReports
from .schedule import schedules


def decode(raw, *, include_fail=False):
    if not isinstance(raw, str) or len(raw) > 65536:
        return None
    try:
        packet = json.loads(
            raw
            if raw.lstrip().startswith("{")
            else base64.b64decode(raw, validate=True)
        )
    except (ValueError, TypeError, RecursionError):
        return None
    if (
        not isinstance(packet, dict)
        or packet.get("message", "ok")
        not in (("ok", "fail") if include_fail else ("ok",))
        or type(packet.get("infoType")) is not int
    ):
        return None
    data = packet.get("data")
    if not isinstance(data, dict):
        return None
    if include_fail:
        return packet["infoType"], data, packet.get("message", "ok") == "ok"
    return packet["infoType"], data


def geometry(points):
    """Distinguish a placeholder, a degenerate outline and nonzero signed area."""
    if not isinstance(points, list) or not 3 <= len(points) <= 512:
        return "missing"
    if not all(
        isinstance(p, list)
        and len(p) == 2
        and all(type(z) in (int, float) and abs(z) <= 10000000 for z in p)
        for p in points
    ):
        return "invalid"
    if all(p == [0, 0] for p in points):
        return "placeholder"
    cross = sum(
        x * v - y * u for (x, y), (u, v) in zip(points, points[1:] + points[:1])
    )
    return "nonzero" if cross else "degenerate"


def room_label(name):
    """Recognize canonical plus-separated base-36 code points."""
    if len(name) <= 160 and re.fullmatch(r"[a-z0-9]{1,4}(?:[+][a-z0-9]{1,4})+", name):
        parts = name.split("+")
        values = [int(t, 36) for t in parts]
        if all(
            32 <= v <= 0x10FFFF and not t.startswith("0") for t, v in zip(parts, values)
        ):
            label = "".join(map(chr, values))
            if label.isprintable() and any(c.isalpha() for c in label):
                return label
    return name


def areas(data):
    rows = data.get("autoAreaValue")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        return None
    seen = set()
    result = []
    for r in rows:
        if (
            not isinstance(r, dict)
            or type(r.get("id")) is not int
            or r["id"] in seen
            or not 0 <= r["id"] <= 2147483647
        ):
            return None
        seen.add(r["id"])
        part = {"id": r["id"], "geometry": geometry(r.get("vertexs"))}
        name = r.get("name")
        if isinstance(name, str):
            name = room_label(name)
        if isinstance(name, str) and 0 < len(name) <= 80 and name.isprintable():
            part["name"] = name
        for key in ("cleanType", "workNoisy", "active", "mode"):
            val = r.get(key)
            if isinstance(val, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,24}", val):
                part[key] = val
        if type(r.get("cleanOrder")) is int and 0 <= r["cleanOrder"] <= 255:
            part["cleanOrder"] = r["cleanOrder"]
        result.append(part)
    return result


def area_summary(value):
    packet = decode(value)
    if not packet or packet[0] != 21004:
        return None
    rows = areas(packet[1])
    if not rows:
        return None
    return {
        "bereiche": len(rows),
        "mit_eckpunkten": sum(r["geometry"] == "nonzero" for r in rows),
        "platzhalter": sum(r["geometry"] == "placeholder" for r in rows),
        "nur_saugen": sum(r.get("cleanType") == "sweepOnly" for r in rows),
    }


def firmware(value):
    packet = decode(value)
    if not packet or packet[0] != 21019:
        return {}
    data = packet[1]
    result = {}
    for key, limit in (("compileVer", 99999999), ("staSignal", 100)):
        if type(data.get(key)) is int and 0 <= data[key] <= limit:
            result[key] = data[key]
    version = data.get("mcuVer")
    if isinstance(version, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,32}", version):
        result["mcuVer"] = version
    return result


def times(data):
    """Only explicit clock fields, never guess epoch, timezone or purpose."""
    result = []
    stack = [("data", data)]
    for _ in range(96):
        if not stack:
            break
        prefix, row = stack.pop()
        if isinstance(row, list):
            stack.extend((prefix, v) for v in row[:16])
            continue
        if not isinstance(row, dict):
            continue
        row = {key.lower().replace("_", ""): v for key, v in row.items()}
        for name in ("", "start", "end", "begin"):
            hour, minute = row.get(name + "hour"), row.get(name + "minute")
            if (
                type(hour) is int
                and type(minute) is int
                and 0 <= hour < 24
                and 0 <= minute < 60
            ):
                result.append(
                    {"field": name or prefix, "time": f"{hour:02}:{minute:02}"}
                )
        for key, item in row.items():
            label = (
                key
                if key
                in (
                    "time",
                    "timer",
                    "start",
                    "end",
                    "starttime",
                    "endtime",
                    "begintime",
                    "timertime",
                    "cleantime",
                    "dnd",
                    "schedule",
                    "quiet",
                    "disturb",
                )
                else "nested"
            )
            if isinstance(item, (dict, list)) and len(stack) < 96:
                stack.append((label, item))
            if (
                label != "nested"
                and isinstance(item, str)
                and re.fullmatch(r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9]", item)
            ):
                result.append({"field": label, "time": item.zfill(5)})
    return result[:32]


class Reports:
    def __init__(self):
        self.maps = MapState()
        self.map_key = None
        self.map_reports = deque(maxlen=96)
        self.rooms = None
        self.map_changes = 0
        self.last_named_snapshot = None
        self.waiting_since = None
        self.clock = None
        self.last_windows = None
        self.last_plans = None
        self.timer_seen = False
        self.zone_reports = ZoneReports()
        self.firmware = None
        self.segments = None
        self.fault = None
        self.errors = deque(maxlen=16)
        self.counters = {}
        self.pending = deque(maxlen=64)

    def publish(self, hass, entry_id):
        """Forward transient reports in receive order on the HA event loop."""
        from .model import DOMAIN

        while self.pending:
            event, details = self.pending.popleft()
            hass.bus.async_fire(
                DOMAIN + "_" + event, {"config_entry_id": entry_id, **details}
            )

    def observe(self, n, value):
        if n not in (122, 127, 132, 119, 120, 121):
            return
        when = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if n == 122:
            if type(value) is int and 0 <= value <= 4294967295 and self.fault != value:
                if value or self.fault:
                    self.errors.append({"utc": when, "code": value})
                    self.pending.append(
                        (
                            "fault_changed",
                            {"utc": when, "previous_code": self.fault, "code": value},
                        )
                    )
                self.fault = value
            return
        if n in (119, 120, 121):
            from .supplies import valid

            if valid(n, value):
                self.counters = {**self.counters, str(n): {"utc": when, "raw": value}}
            return
        if n == 132:
            fields = firmware(value)
            if fields:
                self.firmware = {"utc": when, "values": fields}
            return
        packet = decode(value, include_fail=True)
        if not packet:
            return
        kind, data, ok = packet
        if kind in (21030, 21031):
            self.maps.operation(kind, data, when, ok)
        if not ok:
            return
        if map_edit(kind, data) or kind == 21004:
            # A partial report must not inherit another snapshot's geometry.
            if kind != 21004:
                self.maps.file_tags = ()
            self.zone_reports.invalidate()
            self.maps.zones = None
            self.rooms = None
            if kind == 21004:
                self.maps.working = positive_id(data.get("mapId"))
                self.maps.snapshot_time = when
                self.maps.refresh = False
                self.waiting_since = None
                if not self.maps.working:
                    self.segments = None
            else:
                self.maps.refresh = True
                self.waiting_since = {"utc": when, "type": kind}
                self.segments = None
        self.zone_reports.add(when, kind, data)
        if kind == 21002:
            entries = schedules(data)
            # Reports can be partial. Keep last observations independently.
            for kind, attr in (("quiet_window_candidate", "last_windows"), ("cleaning", "last_plans")):
                subset = [r for r in entries or [] if r["kind"] == kind]
                if subset:
                    setattr(self, attr, {"utc": when, "entries": subset})
            if ("value" in data and entries is None) or any(
                e["kind"] != "quiet_window_candidate" for e in entries or []
            ):
                self.timer_seen = True
            fields = times(data)
            if entries is not None or fields:
                self.clock = {"utc": when, "fields": fields, "entries": entries}
        if kind == 21004:
            key = data.get("mapId")
            if type(key) in (int, str) and 0 < len(str(key)) <= 96:
                key = str(key)
                if self.map_key is not None and key != self.map_key:
                    self.map_changes += 1
                    self.pending.append(
                        (
                            "map_changed",
                            {"utc": when, "change_number": self.map_changes},
                        )
                    )
                    self.maps.zones = None
                    self.rooms = None
                    self.segments = None
                self.map_key = key
            if "value" in data:
                zones = zone_list(data, geometry)
                self.maps.zones = (
                    {"utc": when, "entries": zones} if zones is not None else None
                )
            if "autoAreaValue" in data:
                rows = areas(data)
                self.rooms = {"utc": when, "entries": rows} if rows else None
                if rows:
                    self.last_named_snapshot = self.rooms
        if kind == 30000:
            selection = selected(data)
            if selection:
                ids = selection["segmentId"]
                self.segments = {"utc": when, "ids": ids, "source": "room_selection"}
                if (
                    self.rooms
                    and self.maps.working is not None
                    and str(selection.get("mapId")) == self.map_key
                ):
                    self.segments["rooms"] = [
                        {"id": r["id"], "name": r.get("name")}
                        for r in self.rooms["entries"]
                        if r["id"] in ids
                    ]
                return
            ids = data.get("segmentId")
            if (
                isinstance(ids, list)
                and 0 < len(ids) <= 64
                and all(type(i) is int and 0 <= i <= 2147483647 for i in ids)
            ):
                self.segments = {"utc": when, "ids": ids}

    def private(self):
        return {
            "last_zone_report": self.zone_reports.last,
            "map_observations": {
                "historical_only": True,
                "last_nonempty_room_list": self.last_named_snapshot,
                "last_zone_edit": self.zone_reports.last_edit,
                "pending_after": self.waiting_since,
            },
            "map_context": self.maps.context(),
            "saved_maps": self.maps.catalog,
            "map_operations": list(self.maps.operations),
            "restricted_zones": self.maps.zones,
            "map_reports": list(self.map_reports),
            "last_room_list": self.rooms,
            "map_changes": self.map_changes,
            "last_segment_report": self.segments,
            "time_report_21002": self.clock,
            "timer_or_unknown_seen_since_load": self.timer_seen,
            "lan_device_info": self.firmware,
            "counter_reports": self.counters,
            "fault_changes": list(self.errors),
        }

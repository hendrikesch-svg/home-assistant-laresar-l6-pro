"""Allowlisted pulses and feedback. Reset requires separate confirmation."""

from .supplies import SUPPLIES, RESET, REQUEST, valid

import base64
import json
from collections import deque
from datetime import datetime, timezone

from .history import CHARGING
from .reports import Reports, area_summary

REST = CHARGING | {"idle", "standby", "pause", "paused"}
PULSES = {
    "Verbrauch abfragen": (115, "gettime", REST, None, 15),
    **{k: (115, SUPPLIES[n][2], CHARGING, None, 60) for k, n in RESET.items()},
    **{
        k: (
            125,
            v,
            REST
            | {
                "totaling",
                "areaing",
                "selectroom",
                "sweep",
                "mop",
                "curpointing",
                "pointing",
            },
            None,
            10,
        )
        for k, v in REQUEST.items()
    },
    "Suchen": (13, True, REST, "seek", 10),
    "Absaugen": (135, True, CHARGING, "dust_collection", 60),
    "Wartung": (115, "gettime", REST, None, 15),
}
WATCH = {13, 112, 113, 115, 119, 120, 121, 127, 128, 133, 134, 135, 136, 138}
LABELS = {
    "mainbrush": "Hauptbürste",
    "sidebrush": "Seitenbürste",
    "filter": "Filter",
    "dustbag": "Staubbeutel",
    "dustcollection": "Absaugung",
    "voice": "Sprachpaket",
    "language": "Sprache",
    "dnd": "Ruhemodus",
    "consumable": "Verbrauchsmaterial",
}


def supported(device, action):
    if device is None:
        return False
    dp, _, _, code, _ = PULSES[action]
    if not code:
        # Never reuse a DP explicitly assigned to another standard instruction.
        return device.local_strategy.get(dp, {}).get("status_code") in (
            None,
            {115: "material_reset", 125: "request_data"}.get(dp),
        )
    rule = device.local_strategy.get(dp, {})
    return (
        rule.get("status_code") == code
        and rule.get("value_convert") == "default"
        and getattr(getattr(device, "function", {}).get(code), "type", None)
        == "Boolean"
    )


def structure(v):
    """Report only allowlisted key families, never voice URLs or raw content."""
    if not isinstance(v, str) or len(v) > 65536:
        return []
    try:
        obj = json.loads(
            v
            if v.lstrip().startswith(("{", "["))
            else base64.b64decode(v, validate=True)
        )
    except (ValueError, TypeError, RecursionError):
        return []
    queue = [obj]
    fields = set()
    for _ in range(64):
        if not queue:
            break
        row = queue.pop()
        if isinstance(row, list):
            queue.extend(row[:12])
        if not isinstance(row, dict):
            continue
        for key, item in row.items():
            name = key.lower().replace("_", "")[:64]
            fields.update(label for part, label in LABELS.items() if part in name)
            if isinstance(item, (dict, list)) and len(queue) < 64:
                queue.append(item)
    return sorted(fields)


class Observations:
    def __init__(self):
        self.events = deque(maxlen=80)
        self.last = {}
        self.counters = {}
        self.sequence = 0
        self.signals = {}
        self.maintenance = 0
        self.samples = {}
        self.time_reports = deque(maxlen=32)
        self.area_reports = deque(maxlen=12)
        self.reports = Reports()

    def add(self, n, value, description):
        self.reports.observe(n, value)
        if n not in WATCH:
            return
        self.sequence += 1
        when = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if valid(n, value):
            self.samples[n] = self.sequence
            self.counters[str(n)] = value
            self.maintenance = self.sequence
            description = str(value)
        if n in (13, 135) and value is True:
            self.signals[n] = self.sequence
        fields = structure(value) if n in (115, 127, 128, 133, 134, 136) else []
        if n == 127 and description == "Typ 21002":
            self.time_reports.append([when, time_shape(value)])
        if description == "Typ 21004":
            summary = area_summary(value)
            if summary is not None:
                self.area_reports.append([when, n, summary])
        fingerprint = (description, tuple(fields))
        if self.last.get(n) != fingerprint:
            self.last[n] = fingerprint
            self.events.append([when, n, description, fields])

    def feedback(self, action, after):
        if action in RESET:
            n = RESET[action]
            if (
                self.samples.get(n, 0) > after
                and self.counters.get(str(n)) == SUPPLIES[n][1]
            ):
                return "Gerät meldet den Maximalwert"
            return None
        if action in ("Wartung", "Verbrauch abfragen"):
            return "Zählerdaten empfangen" if self.maintenance > after else None
        if self.signals.get(PULSES[action][0], 0) > after:
            return "LAN-Signal empfangen"
        return None


def maintenance(c):
    baseline = c.config_entry.options.get("service_baseline")
    from .parts import parts

    attrs = {"rohwerte": dict(c.stream.extras.counters)}
    if markers := parts(c):
        attrs["lokale_teile"] = markers
    if not baseline:
        return "Noch nicht vermerkt", attrs
    attrs["vermerkt_am"] = baseline["utc"]
    for key, label in (
        ("total_clean_time", "stunden"),
        ("total_clean_area", "flaeche_m2"),
        ("clean_count", "reinigungen"),
    ):
        current = c.data.get(key)
        if current is None or key not in baseline:
            continue
        diff = current - baseline[key]
        if diff < 0:
            return "Zählerstand prüfen", {"vermerkt_am": baseline["utc"]}
        attrs[label] = round(diff / 3600, 2) if label == "stunden" else diff
    if "stunden" not in attrs:
        return "Warte auf Gesamtdauer", attrs
    return f"{attrs['stunden']:.2f} h seit Wartung".replace(".", ","), attrs


def time_shape(value):
    """Describe each report without disclosing schedules, identifiers or raw keys."""
    if not isinstance(value, str) or len(value) > 65536:
        return []
    try:
        payload = json.loads(
            value
            if value.lstrip().startswith("{")
            else base64.b64decode(value, validate=True)
        )
    except (ValueError, TypeError, RecursionError):
        return []
    if not isinstance(payload, dict) or payload.get("infoType") != 21002:
        return []
    keys = {
        "starttime",
        "endtime",
        "begintime",
        "start",
        "end",
        "hour",
        "minute",
        "time",
        "timer",
        "cleantime",
        "week",
        "weekdays",
        "repeat",
        "enable",
        "enabled",
        "switch",
        "dnd",
        "quiet",
        "disturb",
        "schedule",
        "timelist",
        "timertime",
        "startminute",
        "endminute",
        "starthour",
        "endhour",
    }
    found = set()
    todo = [payload]
    for _ in range(128):
        if not todo:
            break
        row = todo.pop()
        if isinstance(row, list):
            todo.extend(row[:16])
        if not isinstance(row, dict):
            continue
        for key, item in row.items():
            name = key.lower().replace("_", "")
            if name in keys:
                kind = {
                    int: "int",
                    bool: "bool",
                    str: "text",
                    dict: "object",
                    list: "list",
                }.get(type(item), "other")
                found.add(name + "." + kind)
            if isinstance(item, (dict, list)) and len(todo) < 128:
                todo.append(item)
    return sorted(found)

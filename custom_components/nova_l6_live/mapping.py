"""Read-only interpretation of the L6 Pro's map reports."""

import hashlib
import re
from collections import deque
from datetime import datetime, timezone


def zone_list(data, geometry):
    values = data.get("value")
    if not isinstance(values, list) or len(values) > 64:
        return None
    result = []
    for item in values:
        if not isinstance(item, dict) or item.get("active") != "forbid":
            return None
        kind = item.get("forbidType")
        if kind not in ("all", "mop") or geometry(item.get("vertexs")) != "nonzero":
            return None
        row = {"restriction": kind, "vertices": item["vertexs"]}
        if type(item.get("isWall")) is bool:
            row["is_wall"] = item["isWall"]
        result.append(row)
    return result


def selected(data):
    commands = data.get("cmds")
    if not isinstance(commands, list) or not 1 <= len(commands) <= 32:
        return None
    if not all(
        isinstance(c, dict) and isinstance(c.get("data"), dict) for c in commands
    ):
        return None
    selections = [c["data"] for c in commands if c.get("infoType") == 21023]
    if len(selections) != 1 or not any(
        c.get("infoType") == 21005 and c["data"].get("mode") == "reAppointClean"
        for c in commands
    ):
        return None
    selection = selections[0]
    ids = selection.get("segmentId")
    if (
        selection.get("cleanId") != [-3]
        or not isinstance(ids, list)
        or not 1 <= len(ids) <= 64
    ):
        return None
    if not all(type(i) is int and 0 <= i <= 2147483647 for i in ids) or len(
        set(ids)
    ) != len(ids):
        return None
    return selection


def positive_id(value):
    return value if type(value) is int and 0 < value < 2**63 else None


def map_edit(kind, data):
    if kind == 30000:
        commands = data.get("cmds")
        return isinstance(commands, list) and any(
            isinstance(c, dict) and c.get("infoType") in (21003, 21030, 21031)
            for c in commands
        )
    return kind in (21003, 21030) or (
        kind == 21031 and data.get("operate") not in ("getMapsInfo", "save")
    )


def file_tag(value):
    """Match only exact record basenames, never follow a device path."""
    if isinstance(value, str) and len(value) <= 512:
        name = value.rsplit("/", 1)[-1]
        if re.fullmatch(r"[a-zA-Z0-9._-]{12,192}[.](?:txt|bin|dat)", name):
            return hashlib.sha256(name.encode()).digest()
    return None


class MapState:
    def __init__(self):
        self.catalog = None
        self.file_tags = ()
        self.keys = None
        self.working = None
        self.snapshot_time = None
        self.refresh = False
        self.zones = None
        self.operations = deque(maxlen=32)

    def operation(self, kind, data, when, ok):
        op = data.get("operate")
        code = data.get("code")
        if (
            type(code) is not int
            or not -999 <= code <= 999
            or (kind, op)
            not in ((21031, "getMapsInfo"), (21031, "save"), (21030, "split"))
        ):
            return
        success = ok and code == 0
        self.operations.append(dict(utc=when, operation=op, code=code, success=success))
        if op == "getMapsInfo" or success and op == "save":
            self.keys = None
            self.file_tags = ()
        extra = data.get("extra")
        if not success or op != "getMapsInfo" or not isinstance(extra, dict):
            return
        items = extra.get("cloudMapsInfo")
        if not isinstance(items, list) or len(items) > 64:
            return
        uploads = []
        for item in items:
            if not isinstance(item, dict):
                return
            t = item.get("uploadTime")
            if type(t) is not int or not 946684800 <= t <= 4102444800:
                return
            uploads.append(datetime.fromtimestamp(t, timezone.utc).isoformat())
        self.catalog = dict(utc=when, count=len(items), uploads_utc=uploads)

        self.file_tags = tuple(
            tag for item in items if (tag := file_tag(item.get("fileName")))
        )
        self.keys = [positive_id(item.get("mapId")) for item in items]

    def context(self):
        """Compare reported identifiers only. No floor inference or map activation."""
        match = None
        if self.refresh:
            status = "awaiting_snapshot"
        elif not self.snapshot_time:
            status = "no_snapshot"
        elif not self.working:
            status = "unusable_working_id"
        elif self.keys is None or None in self.keys:
            status = "catalog_unverified"
        elif self.keys.count(self.working) > 1:
            status = "ambiguous"
        elif self.working in self.keys:
            status = "unique_id_match"
            match = self.catalog["uploads_utc"][self.keys.index(self.working)]
        else:
            status = "no_id_match"
        return dict(
            status=status,
            snapshot_utc=self.snapshot_time,
            matched_upload_utc=match,
            location_verified=False,
        )

    def summary(self):
        zones = None
        if self.zones is not None:
            rows = self.zones["entries"]
            zones = dict(
                utc=self.zones["utc"],
                all=sum(x["restriction"] == "all" for x in rows),
                mop=sum(x["restriction"] == "mop" for x in rows),
            )
        return dict(
            saved_map_count=self.catalog["count"] if self.catalog else None,
            zone_counts=zones,
            operations=list(self.operations),
        )

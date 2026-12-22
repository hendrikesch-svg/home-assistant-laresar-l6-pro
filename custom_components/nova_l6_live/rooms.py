"""One fresh, explicitly requested room. No map changes or fallback cleaning."""

import base64
import json
import secrets
import time

from .history import ACTIVE, CHARGING
from .mapping import map_edit, selected, zone_list
from .reports import areas, decode, geometry


class Rooms:
    def __init__(self, trace):
        self.trace = trace
        self.last_point_at = float("-inf")
        self.reset()

    def reset(self):
        self.state = None
        self.clear()
        self.drop_route()

    def clear(self):
        self.snapshot = None
        self.ref = None
        self.seen = 0

    def drop_route(self):
        self.request = None
        self.path = None
        self.trace.set_zones([])

    def state_changed(self, state):
        if state not in CHARGING:
            self.clear()
        if (
            state in ACTIVE
            and state != "selectroom"
            and (state != "totaling" or self.state != state)
        ):
            self.drop_route()
        if state in CHARGING and self.state not in CHARGING:
            self.request = None
        self.state = state

    def path_changed(self):
        self.trace.set_zones([])
        if (
            self.request
            and 0 <= time.monotonic() - self.request[2] <= 15
            and self.trace.first == 0
            and self.path is None
        ):
            self.path = (self.trace.paths, self.trace.resets)
        else:
            self.drop_route()

    def observe(self, raw):
        packet = decode(raw)
        if not packet:
            return
        kind, data = packet
        if map_edit(kind, data) or (kind == 21031 and data.get("operate") == "save"):
            self.clear()
            self.drop_route()
            return
        if kind == 30000:
            self.clear()
            self.drop_route()
            choice = selected(data)
            if choice and type(choice.get("mapId")) is int and choice["mapId"] > 0:
                self.request = (choice["mapId"], choice["segmentId"], time.monotonic())
            return
        if kind != 21004:
            return
        key = data.get("mapId")
        rows = areas(data)
        zones = zone_list(data, geometry)
        if any(
            data.get(k) for k in ("virtualWall", "virtualWalls", "wallList", "walls")
        ):
            self.clear()
            self.drop_route()
            return
        if type(key) is not int or not 0 < key < 2**63 or not rows or zones is None:
            self.clear()
            self.drop_route()
            return
        ids = [r["id"] for r in rows]
        # Only a fresh, complete snapshot during this whole-floor path.
        if (
            self.state == "totaling"
            and self.trace.points
            and self.trace.updated
            and (time.monotonic() - self.last_point_at) < 10
        ):
            self.trace.set_zones(zones)
        elif self.state == "totaling":
            self.trace.set_zones([])
        if self.request:
            if key != self.request[0] or not set(self.request[1]).issubset(ids):
                self.drop_route()
            elif (
                self.state == "selectroom"
                and self.path == (self.trace.paths, self.trace.resets)
                and self.trace.points
            ):
                self.trace.set_zones(zones)
        if self.state not in CHARGING:
            return
        if any(row["geometry"] in ("missing", "invalid", "degenerate") for row in rows):
            self.clear()
            return
        snapshot = (key, rows, zones, [r.get("vertexs") for r in data["autoAreaValue"]])
        if self.snapshot != snapshot or not self.available():
            self.ref = secrets.token_hex(4)
            self.snapshot = snapshot
            self.seen = time.monotonic()

    def available(self):
        return bool(
            self.snapshot
            and self.ref
            and self.state in CHARGING
            and 0 <= time.monotonic() - self.seen <= 180
        )

    def options(self):
        if not self.available():
            return None
        ids = [
            r["id"]
            for r in self.snapshot[1]
            if r["id"] > 0
            and r.get("active") == "normal"
            and r.get("cleanType") == "sweepOnly"
        ]
        if not ids:
            return None
        return {
            "location_verified": False,
            "map_ref": self.ref,
            "room_ids": ids,
            "expires_in_s": max(0, int(180 - time.monotonic() + self.seen)),
        }

    def consume(self, ref, room):
        if (
            not self.available()
            or ref != self.ref
            or type(room) is not int
            or room <= 0
        ):
            return None
        key, rows, _, _ = self.snapshot
        if not any(
            r["id"] == room
            and r.get("active") == "normal"
            and r.get("cleanType") == "sweepOnly"
            for r in rows
        ):
            return None
        self.clear()
        payload = {
            "infoType": 30000,
            "data": {
                "cmds": [
                    {
                        "infoType": 21023,
                        "data": {
                            "cleanId": [-3],
                            "extraAreas": [],
                            "mapId": key,
                            "segmentId": [room],
                        },
                    },
                    {"infoType": 21005, "data": {"mode": "reAppointClean"}},
                ],
                "mainCmds": [21005],
            },
        }
        return base64.b64encode(
            json.dumps(payload, separators=(",", ":")).encode()
        ).decode(), key

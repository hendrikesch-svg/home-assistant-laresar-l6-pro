"""Synthetic reports only. Run with Home Assistant dependencies installed."""

import json
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from custom_components.nova_l6_live.dock_guard import blocked
from custom_components.nova_l6_live.reports import Reports
from custom_components.nova_l6_live.rooms import Rooms
from custom_components.nova_l6_live.trace import Trace


def packet(kind, **data):
    return json.dumps({"infoType": kind, "data": data})


def maps(*keys):
    return packet(
        21031,
        operate="getMapsInfo",
        code=0,
        extra={
            "cloudMapsInfo": [
                {"mapId": key, "uploadTime": 1700000000 + i}
                for i, key in enumerate(keys)
            ]
        },
    )


def snapshot(key, x=4):
    return packet(
        21004,
        mapId=key,
        value=[],
        autoAreaValue=[
            {
                "id": 7,
                "active": "normal",
                "name": "Example",
                "cleanType": "sweepOnly",
                "vertexs": [[0, 0], [x, 0], [x, 6], [0, 6]],
            }
        ],
    )


class ReportsTest(unittest.TestCase):
    def setUp(self):
        self.r = Reports()

    def feed(self, *records):
        for raw in records:
            self.r.observe(127, raw)
        return self.r.private()["map_context"]

    def test_exact_match_both_orders(self):
        for messages in [(maps(83, 42), snapshot(42)), (snapshot(42), maps(83, 42))]:
            self.r = Reports()
            ctx = self.feed(*messages)
            self.assertEqual(ctx["status"], "unique_id_match")
            self.assertFalse(ctx["location_verified"])
            self.assertEqual(
                ctx["matched_upload_utc"], self.r.maps.catalog["uploads_utc"][1]
            )

    def test_no_inferred_match(self):
        for key in (0, -1, None, True, "42"):
            self.assertEqual(
                self.feed(maps(42), snapshot(key))["status"], "unusable_working_id"
            )
        self.assertEqual(self.feed(snapshot(11))["status"], "no_id_match")
        self.assertEqual(self.feed(maps(11, 11))["status"], "ambiguous")

    def test_catalog_refresh(self):
        self.feed(snapshot(11), maps(11))
        for raw in (
            packet(21031, operate="save", code=0),
            packet(21031, operate="getMapsInfo", code=2),
        ):
            self.assertEqual(self.feed(raw)["status"], "catalog_unverified")
            self.assertIsNotNone(self.r.rooms)
            self.feed(maps(11))

    def test_nested_edit(self):
        self.feed(snapshot(11), maps(11))
        edit = packet(30000, cmds=[{"infoType": 21003, "data": {"value": []}}])
        self.assertEqual(self.feed(edit)["status"], "awaiting_snapshot")
        self.assertIsNone(self.r.rooms)
        self.assertIsNone(self.r.maps.zones)
        self.assertEqual(self.feed(snapshot(11))["status"], "unique_id_match")

    def test_partial_placeholder_packet(self):
        self.feed(snapshot(-1), packet(21004, mapId=-1))
        self.assertIsNone(self.r.rooms)
        self.assertIsNone(self.r.maps.zones)
        self.assertIsNone(self.r.zone_reports.last)

    def test_room_geometry_change(self):
        rooms = Rooms(Trace())
        rooms.state_changed("fullcharge")
        rooms.observe(snapshot(42))
        ref = rooms.options()["map_ref"]
        rooms.observe(snapshot(42, 8))
        self.assertIsNone(rooms.consume(ref, 7))
        self.assertIsNotNone(rooms.consume(rooms.options()["map_ref"], 7))
        self.assertIsNone(rooms.options())

    def test_timer_latch(self):
        self.feed(
            packet(21002, value=[{"startTime": 60, "endTime": 0, "cleanMode": 0}]),
            packet(21002, value=[{"startTime": 3600, "endTime": 7200}]),
        )
        self.assertTrue(self.r.timer_seen)

    def test_invalid_timer(self):
        self.feed(packet(21002, value=[{"cleanMode": 0}]))
        self.assertTrue(self.r.timer_seen)


class DailyGuardTest(unittest.TestCase):
    def test_midnight_and_rollback(self):
        marker = dict(day="2025-01-03", utc="2025-01-03T23:59:50+00:00")
        for day, minute in ((2, 30), (3, 59), (4, 0)):
            self.assertTrue(
                blocked(marker, datetime(2025, 1, day, 0, minute, tzinfo=timezone.utc))
            )
        self.assertFalse(
            blocked(marker, datetime(2025, 1, 4, 0, 1, tzinfo=timezone.utc))
        )

    def test_repeated_hour(self):
        tz = ZoneInfo("Europe/Berlin")
        first = datetime(2025, 10, 26, 2, 15, tzinfo=tz)
        marker = dict(
            day=first.date().isoformat(), utc=first.astimezone(timezone.utc).isoformat()
        )
        self.assertTrue(blocked(marker, first.replace(fold=1)))


class ObservationTest(unittest.TestCase):
    def test_edit_then_catalog_operations(self):
        r = Reports()
        area = {
            "active": "forbid",
            "forbidType": "all",
            "vertexs": [[2, 2], [8, 2], [8, 8], [2, 8]],
        }
        thin = {**area, "vertexs": [[0, 0], [20, 20], [21, 19], [1, -1]]}
        for raw in [
            snapshot(88),
            packet(30000, cmds=[dict(infoType=21003, data={"value": [area, thin]})]),
            packet(21031, operate="save", code=0),
            packet(21031, operate="delete", mapId=77, code=0),
            maps(89),
        ]:
            r.observe(127, raw)
        data = r.private()
        self.assertEqual(data["map_context"]["status"], "awaiting_snapshot")
        self.assertIsNone(data["last_room_list"])
        self.assertIsNone(data["last_zone_report"])
        h = data["map_observations"]
        self.assertTrue(h["historical_only"])
        self.assertEqual(h["last_nonempty_room_list"]["entries"][0]["name"], "Example")
        self.assertEqual(h["pending_after"]["type"], 21031)
        self.assertEqual(
            [x["geometry_hint"] for x in h["last_zone_edit"]["entries"]],
            ["polygon", "narrow_polygon"],
        )
        self.assertNotIn("vertices", str(r.zone_reports.events))
        r.observe(127, snapshot(89))
        self.assertIsNone(r.private()["map_observations"]["pending_after"])
        self.assertIsNone(r.segments)
        self.assertEqual(r.maps.zones["entries"], [])

    def test_empty_edit_replaces_previous(self):
        r = Reports()
        for value in [
            [
                {
                    "active": "forbid",
                    "forbidType": "all",
                    "vertexs": [[0, 0], [1, 1], [2, 2], [3, 3]],
                }
            ],
            [],
        ]:
            r.observe(127, packet(21003, value=value))
            entries = r.private()["map_observations"]["last_zone_edit"]["entries"]
            if value:
                self.assertEqual(entries[0]["geometry_hint"], "collinear")
            else:
                self.assertEqual(entries, [])
        self.assertIsNone(Reports().private()["map_observations"]["last_zone_edit"])

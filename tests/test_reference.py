"""Synthetic reference and telemetry. No floor data required."""

import json
import tempfile
import unittest
from pathlib import Path

from custom_components.nova_l6_live.reference import Reference, load_reference
from custom_components.nova_l6_live.stream import Stream


def template():
    return dict(
        version=1,
        grid=["1" * 100] * 120,
        rooms=[["Example", 40, 55]],
        origin=[50, 60],
        units=40,
        station=[15, 40],
        start=[20, 40],
        walls=[[60, 15, 60, 35]],
        restricted=[[60, 70, 80, 100]],
    )


def track(key=1, x=-1200, y=800):
    return {
        "123": json.dumps(
            {
                "message": "ok",
                "infoType": 21011,
                "data": {
                    "pathID": key,
                    "startPos": 0,
                    "pointCounts": 48,
                    "totalPoints": 48,
                    "posArray": [[x + j * 25, y] for j in range(48)],
                },
            }
        )
    }


class TestReference(unittest.TestCase):
    def setUp(self):
        self.stream = Stream()
        self.t = self.stream.trace
        self.t.reference = Reference(template())

    def test_fallback_with_fresh_restrictions(self):
        from custom_components.nova_l6_live.coverage import draw_map

        self.t.reference = Reference(dict(template(), room_ids=[9]))
        self.stream.merge({"105": "chargring"}, 1)
        self.stream.merge({"105": "totaling"}, 2)
        self.stream.merge(track(), 3)
        self.assertEqual(self.t.reference_state(), "estimated_overlay")

        def snap(room):
            row = dict(id=room, name="Example", vertexs=[[0, 0]] * 4)
            wall = dict(
                active="forbid",
                forbidType="all",
                isWall=True,
                vertexs=[[0, 0], [20, 0], [20, 400], [0, 400]],
            )
            data = dict(mapId=18, autoAreaValue=[row], value=[wall])
            self.stream.merge(
                {"127": json.dumps(dict(message="ok", infoType=21004, data=data))}, 4
            )

        snap(8)
        self.assertEqual(self.t.reference_state(), "different_rooms")
        self.assertTrue(self.t.zones[0]["is_wall"])
        self.stream.merge({"105": "totaling"}, 5)
        pts = sorted(self.t.points.items())
        self.assertEqual(self.t.render(), draw_map(pts, self.t.zones))
        self.assertNotEqual(self.t.render(), draw_map(pts, []))
        self.assertNotEqual(
            self.t.render(), draw_map(pts, [dict(self.t.zones[0], is_wall=False)])
        )
        snap(9)
        self.assertEqual(self.t.reference_state(), "estimated_overlay")
        self.stream.merge(track(key=2), 6)
        self.assertFalse(self.t.zones)

    def test_idle_then_both_message_orders(self):
        self.assertEqual(self.t.reference_state(), "reference")
        self.assertTrue(self.t.render().startswith(b"\x89PNG"))
        for i, pair in enumerate(
            [({"105": "totaling"}, track()), (track(2), {"105": "totaling"})]
        ):
            self.stream.merge({"105": "fullcharge"}, 100 * i)
            self.stream.merge(pair[0], 100 * i + 5)
            self.stream.merge(pair[1], 100 * i + 10)
            self.assertEqual(self.t.reference_state(), "estimated_overlay")
            self.assertTrue(self.t.render().startswith(b"\x89PNG"))

    def test_no_dock(self):
        self.stream.merge({"105": "totaling", **track()}, 70)
        self.assertEqual(self.t.reference_state(), "unverified_start")

    def test_lift(self):
        self.stream.merge({"105": "fullcharge"}, 0)
        self.stream.merge({"122": 1048576}, 5)
        self.stream.merge({"105": "totaling", **track()}, 15)
        self.assertEqual(self.t.reference_state(), "unverified_start")

    def test_stale(self):
        self.stream.merge({"105": "charging"}, 1)
        self.stream.merge({"105": "totaling", **track()}, 135)
        self.assertEqual(self.t.reference_state(), "unverified_start")

    def test_other_floor(self):
        self.stream.merge({"105": "charging"}, 1)
        self.stream.merge({"105": "totaling", **track(3, 0, 0)}, 10)
        self.assertEqual(self.t.reference_state(), "different_start")
        self.assertTrue(self.t.render().startswith(b"\x89PNG"))

    def test_trailing_mismatch(self):
        points = [(i, (-1200, 800)) for i in range(1000)]
        points.extend((i, (9999, 9999)) for i in range(1000, 1020))
        self.assertEqual(self.t.reference.match(points, True), "outside_reference")

    def test_missing_first_block(self):
        self.assertEqual(
            self.t.reference.match([(2, (-1200, 800))], True), "unverified_start"
        )

    def test_empty_preflight(self):
        self.stream.merge({"105": "chargring"}, 0)
        for k in (1, 2, 3):
            pkt = json.loads(track(k)["123"])
            pkt["data"].update(pointCounts=0, totalPoints=0, posArray=[])
            self.stream.merge({"123": json.dumps(pkt)}, k * 10)
            if k == 1:
                self.stream.merge({"105": "totaling"}, 12)
            self.assertFalse(self.t.departure)
        self.stream.merge(track(3), 41)
        self.assertEqual(self.t.reference_state(), "estimated_overlay")
        self.stream.merge(track(4), 44)
        self.assertFalse(self.t.departure)

    def test_labels_and_wall(self):
        from custom_components.nova_l6_live.reports import room_label
        from custom_components.nova_l6_live.restrictions import inspect_rows

        self.assertEqual(room_label("23+70+2r+2w+2t"), "K" + chr(252) + "che")
        for raw in ["Room1", "A+B", "1+0", "3e++3b", "zzzz+zzzz"]:
            self.assertEqual(room_label(raw), raw)
        row = dict(vertexs=[[1, 1], [1, 30], [2, 30], [2, 1]], isWall=True)
        self.assertTrue(inspect_rows([row])[0]["is_wall"])
        row["isWall"] = "true"
        self.assertNotIn("is_wall", inspect_rows([row])[0])

    def test_synthetic_alignment(self):
        ref = self.t.reference

        def region(x, y, w, h):
            return dict(
                restriction="all",
                vertices=[
                    ((u - 51) * 40, (62 - v) * 40)
                    for u, v in [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                ],
            )

        zones = dict(entries=[region(60, 70, 20, 30), region(59.5, 15, 1, 20)])
        rooms = dict(entries=[dict(name="Example")])
        new = ref.align(rooms, zones)
        self.assertTrue(new.adjusted)
        zones["entries"][0]["is_wall"] = True
        self.assertFalse(ref.align(rooms, zones).adjusted)
        self.assertEqual(new.origin, (51, 62))
        self.assertEqual(new.project((0, 0)), (51, 62))
        self.assertFalse(ref.align(dict(entries=[{"name": "Other"}]), zones).adjusted)
        self.assertFalse(
            ref.align(
                rooms, dict(entries=[region(10, 30, 1, 20), region(60, 70, 20, 30)])
            ).adjusted
        )

    def test_faulty_config(self):
        with tempfile.TemporaryDirectory() as d:
            fn = Path(d) / "file.json"
            self.assertIsNone(load_reference(fn))
            for bad in [
                template() | dict(units=0),
                template() | dict(units=float("inf")),
                template() | dict(rooms=[]),
                template() | dict(grid=["1"]),
            ]:
                fn.write_text(json.dumps(bad))
                self.assertIsNone(load_reference(fn))
            fn.write_text(json.dumps(template()))
            self.assertIsNotNone(load_reference(fn))

    def test_live_snapshot_replacement(self):
        self.t.reference = Reference(dict(template(), room_ids=[9]))

        def send(rows, room=9, kind=21004):
            data = dict(
                mapId=18,
                autoAreaValue=[dict(id=room, name="Example", vertexs=[[0, 0]] * 4)],
            )
            if rows is not None:
                data["value"] = rows
            self.stream.merge(
                {"127": json.dumps(dict(infoType=kind, data=data, message="ok"))}, 10
            )
            return self.t.reference

        wall = dict(
            active="forbid",
            forbidType="all",
            isWall=True,
            vertexs=[[0, 0], [20, 0], [20, 400], [0, 400]],
        )
        area = dict(
            active="forbid",
            forbidType="mop",
            vertexs=[[0, 0], [500, 0], [500, 400], [0, 400]],
        )
        ref = send([wall, area])
        self.assertEqual(ref.zone_source, "lan_snapshot")
        self.assertEqual(len(ref.walls), 1)
        self.assertEqual(ref.polygons[0][0], "mop")
        self.assertNotEqual(ref.render([]), send([]).render([]))
        self.assertEqual(self.t.reference.zone_source, "lan_snapshot")
        self.assertEqual(self.t.reference.walls, [])
        for bad in (
            send([wall], room=8),
            send(None),
            send([area], kind=21003),
            send([dict(area, vertexs=[[0, 0], [8000, 0], [8000, 100]])]),
        ):
            self.assertEqual(bad.zone_source, "unverified")
            self.assertFalse(bad.walls or bad.boxes or bad.polygons)
        self.assertEqual(send([wall]).zone_source, "lan_snapshot")

"""Private, read-only raster reference. Never used to address rooms or issue commands."""

import io
import json
import logging
from copy import copy
from datetime import datetime, timezone
from math import hypot, isfinite
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .coverage import segments

COLORS = (
    "#2cae98",
    "#3489d8",
    "#ec7881",
    "#478e7d",
    "#9b83ca",
    "#dd9748",
    "#5396a8",
    "#b96999",
    "#729646",
)
FILE = "nova_l6_reference.json"


def configured_reference(filename, bundled):
    path = Path(filename)
    if path.exists() or path.is_symlink():
        return load_reference(path)
    return load_reference(bundled)


def load_reference(filename):
    try:
        path = Path(filename)
        if path.is_symlink() or not path.is_file():
            return None
        with path.open("rb") as f:
            data = f.read(250001)
        if len(data) > 250000:
            raise ValueError
        return Reference(json.loads(data))
    except (
        OSError,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        AttributeError,
        ZeroDivisionError,
        OverflowError,
        RecursionError,
    ):
        logging.getLogger(__name__).warning(
            "Lokale Kartenreferenz unlesbar. Fahrspur bleibt verfügbar."
        )
        return None


def number(v, lo, hi):
    if type(v) not in (int, float) or not isfinite(v) or not lo <= v <= hi:
        raise ValueError
    return v


class Reference:
    def __init__(self, data):
        self.grid = data["grid"]
        rooms = data["rooms"]
        if (
            data["version"] != 1
            or not isinstance(rooms, list)
            or not 1 <= len(rooms) <= 9
        ):
            raise ValueError
        if not isinstance(self.grid, list) or not 10 <= len(self.grid) <= 600:
            raise ValueError
        self.w, self.h = len(self.grid[0]), len(self.grid)
        if not 10 <= self.w <= 600 or any(
            not isinstance(row, str)
            or len(row) != self.w
            or not set(row) <= set("." + "0123456789"[: len(rooms) + 1])
            for row in self.grid
        ):
            raise ValueError

        def xy(x, y):
            return number(x, 0, self.w - 1), number(y, 0, self.h - 1)

        self.names = []
        for name, x, y in rooms:
            if (
                not isinstance(name, str)
                or not name.isprintable()
                or not 1 <= len(name) <= 28
            ):
                raise ValueError
            self.names.append((name, *xy(x, y)))
        self.origin = xy(*data["origin"])
        self.units = number(data["units"], 1, 1000)
        self.station = xy(*data["station"])
        self.start = xy(*data["start"])
        self.walls = [(xy(x, y), xy(u, v)) for x, y, u, v in data.get("walls", [])]
        self.boxes = [(xy(x, y), xy(u, v)) for x, y, u, v in data.get("restricted", [])]
        if len(self.walls) + len(self.boxes) > 32 or any(
            a[0] >= b[0] or a[1] >= b[1] for a, b in self.boxes
        ):
            raise ValueError
        self.full_scan = data.get("full_scan") is True
        self.area_ids = data.get("room_ids", [])
        if self.area_ids and (
            not isinstance(self.area_ids, list)
            or len(self.area_ids) != len(self.names)
            or any(type(i) is not int or i < 0 for i in self.area_ids)
            or len(set(self.area_ids)) != len(self.area_ids)
        ):
            raise ValueError
        self.zone_source = "reference"
        self.polygons = []
        self.archived = False
        self.native = data.get("native") is True
        self.fingerprint = None
        if isinstance(data.get("catalog_tag"), str) and len(data["catalog_tag"]) == 64:
            self.fingerprint = bytes.fromhex(data["catalog_tag"])
        if self.native:
            zones = data.get("native_zones")
            if zones is None:
                self.zone_source = "unverified"
            else:
                if not isinstance(zones, list) or len(zones) > 64:
                    raise ValueError
                temp = self.with_zones(zones)
                if temp is None:
                    raise ValueError
                self.walls, self.polygons = temp.walls, temp.polygons
                self.zone_source = "saved"
        self.adjusted = False
        self.loaded = datetime.now(timezone.utc)
        self.scale = min(1390 / self.w, 1280 / self.h)
        self.base = self.background()

    def snapshot(self, reports):
        """Apply one complete LAN report. Never reuse a previous report's polygons."""
        rooms, zones = reports.rooms, reports.maps.zones
        if not self.area_ids:
            return self.align(rooms, zones)
        if not reports.maps.snapshot_time and not reports.maps.refresh:
            return self
        blank = copy(self)
        blank.boxes, blank.walls, blank.polygons = [], [], []
        blank.zone_source = "unverified"
        if (
            reports.maps.refresh
            or not reports.maps.working
            or not rooms
            or not zones
            or rooms["utc"] != zones["utc"]
        ):
            return blank
        expected = {k: name for k, (name, _, _) in zip(self.area_ids, self.names)}
        if {r["id"]: r.get("name") for r in rooms["entries"]} != expected:
            return blank
        base = self if self.native else self.align(rooms, zones)
        return base.with_zones(zones["entries"]) or blank

    def with_zones(self, entries):
        current = copy(self)
        blank = None
        current.boxes, current.walls, current.polygons = [], [], []
        for item in entries:
            from .reports import geometry

            if (
                item.get("restriction") not in ("all", "mop")
                or geometry(item.get("vertices")) != "nonzero"
            ):
                return blank
            pts = [current.project(v) for v in item["vertices"]]
            if any(
                not (-12 <= x <= self.w + 12 and -12 <= y <= self.h + 12)
                for x, y in pts
            ):
                return blank
            if item.get("is_wall"):
                if len(pts) != 4 or item["restriction"] != "all":
                    return blank

                # Midpoints of the two opposite short edges.
                def mid(i):
                    a, b = pts[i], pts[(i + 1) % 4]
                    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

                edges = [(mid(i), mid(i + 2)) for i in (0, 1)]
                a, b = max(
                    edges, key=lambda e: hypot(e[0][0] - e[1][0], e[0][1] - e[1][1])
                )
                current.walls.append((a, b))
            else:
                current.polygons.append((item["restriction"], pts))
        current.zone_source = "lan_snapshot"
        return current

    def align(self, rooms, zones):
        """Refine the display only for one distinct rectangle and one thin barrier.
        Require exact names, consistent dimensions, direction, scale and offset.
        """
        if not rooms or not zones or len(self.boxes) != 1 or len(self.walls) != 1:
            return self
        if sorted(r.get("name", "") for r in rooms["entries"]) != sorted(
            name for name, _, _ in self.names
        ):
            return self
        items = zones["entries"]
        if len(items) != 2 or any(
            e["restriction"] != "all" or len(e["vertices"]) != 4 for e in items
        ):
            return self

        def bounds(vertices):
            xs, ys = zip(*vertices)
            return (
                (min(xs) + max(xs)) / 2,
                (min(ys) + max(ys)) / 2,
                max(xs) - min(xs),
                max(ys) - min(ys),
            )

        wall, box = sorted(
            (bounds(e["vertices"]) for e in items),
            key=lambda b: min(b[2:]) / max(b[2:]) if max(b[2:]) else 1,
        )
        if max(wall[2:]) < 1 or min(wall[2:]) > max(wall[2:]) * 0.1 or min(box[2:]) < 1:
            return self
        for entry in items:
            if "is_wall" in entry and entry["is_wall"] != (
                bounds(entry["vertices"]) == wall
            ):
                return self
        line, area = bounds(self.walls[0]), bounds(self.boxes[0])
        dx, dy = line[0] - area[0], line[1] - area[1]
        if hypot(dx, dy) < 20:
            return self
        units = hypot(wall[0] - box[0], wall[1] - box[1]) / hypot(dx, dy)
        if not 0.94 * self.units <= units <= 1.06 * self.units:
            return self
        if any(
            abs(actual / units - expected) > max(4, expected * 0.13)
            for actual, expected in zip(wall[2:] + box[2:], line[2:] + area[2:])
        ):
            return self
        origins = [
            (u - x / units, v + y / units)
            for (x, y, _, _), (u, v, _, _) in ((wall, line), (box, area))
        ]
        (x1, y1), (x2, y2) = origins
        if hypot(x1 - x2, y1 - y2) > 3:
            return self
        x, y = (x1 + x2) / 2, (y1 + y2) / 2
        if hypot(x - self.origin[0], y - self.origin[1]) > 6:
            return self
        result = copy(self)
        result.origin = x, y
        result.units = units
        result.adjusted = True
        return result

    def project(self, p):
        return self.origin[0] + p[0] / self.units, self.origin[1] - p[1] / self.units

    def inside(self, p):
        x, y = map(round, self.project(p))
        return 0 <= x < self.w and 0 <= y < self.h and self.grid[y][x] != "0"

    def match(self, points, departure):
        if not points:
            return "reference"
        if not departure or points[0][0] != 0:
            return "unverified_start"
        x, y = self.project(points[0][1])
        if hypot(x - self.start[0], y - self.start[1]) * self.units > 175:
            # A reset scan can start near zero. Only accept that case with
            # matching landmarks or a strongly matching multi-room trajectory.
            if not (self.full_scan or self.adjusted) or hypot(*points[0][1]) > 100:
                return "different_start"
            if self.full_scan and not self.adjusted:
                # A reset scan without current landmarks needs broad agreement
                # on both axes and substantial evidence in several room masks.
                if len(points) < 1800:
                    return "different_start"
                hits = {}
                cells = []
                for _, p in points[:: max(1, len(points) // 650)]:
                    if self.inside(p):
                        x, y = map(round, self.project(p))
                        cells.append((x, y))
                        k = self.grid[y][x]
                        if k.isdigit():
                            hits[k] = hits.get(k, 0) + 1
                if sum(n >= 22 for n in hits.values()) < 3 or len(cells) < 0.95 * len(
                    points[:: max(1, len(points) // 650)]
                ):
                    return "different_start"
                xx, yy = zip(*cells)
                if (
                    max(xx) - min(xx) < 0.66 * self.w
                    or max(yy) - min(yy) < 0.75 * self.h
                ):
                    return "different_start"
            xs, ys = zip(*(p for _, p in points))
            if min(max(xs) - min(xs), max(ys) - min(ys)) < 3000 or len(points) < 900:
                return "waiting_for_path"
        if len(points) < 24:
            return "waiting_for_path"
        # Test both overall fit and the latest segment. Never stretch an unrelated path.
        for sample in (points[:: max(1, len(points) // 600)], points[-100:]):
            if sum(self.inside(p) for _, p in sample) < 0.88 * len(sample):
                return "outside_reference"
        return "estimated_overlay"

    def pos(self, p):
        return round(800 + (p[0] - (self.w - 1) / 2) * self.scale), round(
            732 + (p[1] - (self.h - 1) / 2) * self.scale
        )

    def background(self):
        canvas = Image.new("RGB", (1600, 1570), "#f3f7fa")
        draw = ImageDraw.Draw(canvas)
        for y in range(50, 1400, 48):
            for x in range(32, 1600, 48):
                draw.circle((x, y), 1, fill="#d5dfe8")
        for y, row in enumerate(self.grid):
            for x, k in enumerate(row):
                if k == "0":
                    continue
                a, b = self.pos((x - 0.5, y - 0.5))
                c, d = self.pos((x + 0.5, y + 0.5))
                draw.rectangle(
                    (a, b, c - 1, d - 1),
                    fill="#b1bfc9" if k == "." else COLORS[int(k) - 1],
                )
        for y, row in enumerate(self.grid):
            for x, k in enumerate(row):
                if k == "0":
                    continue
                for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0)):
                    other = (
                        self.grid[y + dy][x + dx]
                        if 0 <= y + dy < self.h and 0 <= x + dx < self.w
                        else "0"
                    )
                    if k != other:
                        u, v = x + dx / 2, y + dy / 2
                        draw.line(
                            [
                                self.pos((u - dy / 2, v - dx / 2)),
                                self.pos((u + dy / 2, v + dx / 2)),
                            ],
                            fill="#426179" if other == "0" else "#d7eff3",
                            width=4 if other == "0" else 2,
                        )
        return canvas

    def render(self, points):
        image = self.base.copy()
        draw = ImageDraw.Draw(image, "RGBA")

        def route(p):
            return self.pos(self.project(p))

        pairs = [(route(a), route(b)) for a, b in segments(points)]
        for pair in pairs:
            draw.line(pair, fill=(38, 84, 108, 100), width=6)
        for pair in pairs:
            draw.line(pair, fill=(255, 255, 255, 240), width=4)
        for kind, coords in self.polygons:
            rgb = (52, 120, 240) if kind == "mop" else (222, 53, 52)
            draw.polygon(
                [self.pos(v) for v in coords],
                fill=(*rgb, 95),
                outline=(*rgb, 255),
                width=4,
            )
        for a, b in self.boxes:
            draw.rectangle(
                (self.pos(a), self.pos(b)),
                fill=(246, 68, 59, 105),
                outline="#d73a37",
                width=4,
            )
        for a, b in self.walls:
            x, y = self.pos(a)
            u, v = self.pos(b)
            n = max(1, round(hypot(u - x, v - y) / 23))
            for i in range(n):
                draw.line(
                    [(x + t * (u - x) / n, y + t * (v - y) / n) for t in (i, i + 0.65)],
                    fill="#cf292f",
                    width=7,
                )
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 29)
            latin = True
        except OSError:
            font = ImageFont.load_default(size=30)
            latin = False
        for name, x, y in self.names:
            if not latin:
                for char, sub in zip(
                    "äöüÄÖÜß", ("ae", "oe", "ue", "Ae", "Oe", "Ue", "ss")
                ):
                    name = name.replace(char, sub)
            u, v = self.pos((x, y))
            width = round(draw.textlength(name, font=font) / 2) + 18
            u = min(1590 - width, max(10 + width, u))
            draw.rounded_rectangle(
                (u - width, v - 23, u + width, v + 23),
                radius=22,
                fill=(255, 255, 255, 235),
                outline="#bbd0dc",
                width=2,
            )
            draw.text((u, v), name, font=font, anchor="mm", fill="#132e45")
        u, v = self.pos(self.station)
        draw.circle((u, v), 23, fill="#528122", outline="white", width=4)
        draw.polygon(
            [
                (u + 4, v - 15),
                (u - 10, v + 1),
                (u, v + 1),
                (u - 4, v + 15),
                (u + 11, v - 3),
                (u + 2, v - 3),
            ],
            fill="white",
        )
        if points:
            draw.circle(
                route(points[0][1]), 12, fill="#ffb132", outline="white", width=3
            )
            last = route(points[-1][1])
            draw.circle(last, 21, fill="#173c57", outline="white", width=4)
            draw.circle(last, 8, fill="#63eee4")
        draw.line((96, 1420, 1504, 1420), fill="#d1dce4", width=2)
        title = (
            "Referenzkarte  /  Position ca."
            if points
            else "Referenzkarte  /  Ohne Fahrspur"
        )
        if self.native:
            title = (
                ("Archivkarte" if self.archived else "Roboterkarte")
                + "  /  "
                + ("Fahrspur" if points else "Ohne Fahrspur")
            )
        draw.text(
            (800, 1473),
            title,
            font=ImageFont.load_default(size=35),
            anchor="mm",
            fill="#193d53",
        )
        draw.text(
            (800, 1522),
            {
                "saved": "Sperren laut gespeicherter Karte",
                "reference": "Sperren laut Vorlage  /  Stand der Kartenerfassung",
                "lan_snapshot": "Sperren laut letzter passender LAN-Meldung",
                "unverified": "Sperren unbekannt",
            }[self.zone_source],
            font=ImageFont.load_default(size=27),
            anchor="mm",
            fill="#486278",
        )
        out = io.BytesIO()
        image.resize((800, 785), Image.Resampling.LANCZOS).save(out, "PNG")
        return out.getvalue()

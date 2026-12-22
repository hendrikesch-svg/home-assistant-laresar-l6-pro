"""Keep reported zone edits separate from confirmed working-map snapshots."""

from collections import deque
from datetime import datetime, timezone
from math import hypot


def shape(value):
    if (
        not isinstance(value, list)
        or not 2 <= len(value) <= 512
        or not all(
            isinstance(p, list)
            and len(p) == 2
            and all(type(n) in (float, int) and abs(n) <= 10000000 for n in p)
            for p in value
        )
    ):
        return "invalid"
    unique = set(map(tuple, value))
    if len(unique) == 1:
        return "point"
    if len(unique) == 2:
        return "line"
    return "polygon"


def quadrilateral_hint(points):
    """Estimate elongation using the longest side and perpendicular span."""
    sides = list(zip(points, points[1:] + points[:1]))
    a, b = max(
        sides, key=lambda pair: hypot(pair[0][0] - pair[1][0], pair[0][1] - pair[1][1])
    )
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    if not length:
        return {}
    offsets = [(dx * (y - a[1]) - dy * (x - a[0])) / length for x, y in points]
    width = max(offsets) - min(offsets)
    if width <= 1e-8:
        return {"geometry_hint": "collinear"}
    return {
        "aspect_ratio": round(length / width, 2),
        "geometry_hint": "narrow_polygon" if length / width >= 12 else "polygon",
    }


def inspect_rows(values):
    if not isinstance(values, list) or len(values) > 64:
        return None
    result = []
    for item in values:
        if not isinstance(item, dict):
            return None
        points = item.get("vertexs")
        kind = item.get("forbidType")
        mode = item.get("active")
        geometry = shape(points)
        entry = dict(
            active=mode
            if mode in ("forbid", "wall", "virtualWall", "normal", "line")
            else "other",
            restriction=kind
            if kind in ("all", "mop", "wall", "line", "virtualWall", "sweep")
            else "other",
            shape=geometry,
            count=len(points) if isinstance(points, list) else 0,
        )
        if type(item.get("isWall")) is bool:
            entry["is_wall"] = item["isWall"]
        if geometry != "invalid":
            entry["vertices"] = points
            if geometry == "polygon" and len(points) == 4:
                entry.update(quadrilateral_hint(points))
        result.append(entry)
    return result


class ZoneReports:
    def __init__(self):
        self.events = deque(maxlen=32)
        self.last_edit = None
        self.last = None
        self.preview = None
        self.updated = None

    def invalidate(self):
        self.last = None
        self.preview = None
        self.updated = None

    def add(self, utc, kind, data):
        if kind == 30000:
            cmds = data.get("cmds")
            if not isinstance(cmds, list) or len(cmds) > 32:
                return
            for cmd in cmds:
                if isinstance(cmd, dict) and isinstance(cmd.get("data"), dict):
                    self.record(utc, cmd.get("infoType"), cmd["data"], True)
        else:
            self.record(utc, kind, data, False)

    def record(self, utc, kind, data, nested):
        if type(kind) is not int or not 21000 <= kind <= 21999:
            return
        values = data.get("value")
        geometric = isinstance(values, list) and any(
            isinstance(v, dict) and "vertexs" in v for v in values[:64]
        )
        if (
            kind not in (21003, 21004)
            and not geometric
            and not any(
                k in data for k in ("wallList", "virtualWall", "virtualWalls", "walls")
            )
        ):
            return
        combined = []
        fields = []
        for key in ("value", "wallList", "virtualWall", "virtualWalls", "walls"):
            if key not in data:
                continue
            values = data[key]
            if key != "value" and isinstance(values, list):
                if shape(values) == "line":
                    values = [{"vertexs": values}]
                else:
                    values = [
                        {"vertexs": v} if isinstance(v, list) else v for v in values
                    ]
            rows = inspect_rows(values)
            if rows is None:
                self.invalidate()
                return
            event = dict(utc=utc, type=kind, nested=nested, field=key)
            combined.extend(rows)
            fields.append(key)
            self.events.append(
                {
                    **event,
                    "entries": [
                        {k: v for k, v in r.items() if k != "vertices"} for r in rows
                    ],
                }
            )

        if fields:
            self.last = dict(
                utc=utc,
                type=kind,
                nested=nested,
                field="+".join(fields),
                entries=combined,
            )
            if kind == 21003:
                self.last_edit = self.last
            self.preview = [r for r in combined if r["shape"] in ("polygon", "line")]
            self.updated = datetime.now(timezone.utc)


def render_zones(entries):
    """Display only one report. Never infer walls, room boundaries or scale."""
    import io

    from PIL import Image, ImageDraw

    coords = [p for r in entries for p in r["vertices"]]
    if not coords:
        return None
    xs, ys = zip(*coords)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    scale = min(1440 / max(1, max(xs) - min(xs)), 980 / max(1, max(ys) - min(ys)))
    image = Image.new("RGB", (1600, 1120), "#0c1a28")
    draw = ImageDraw.Draw(image, "RGBA")
    for x in range(0, 1600, 80):
        draw.line((x, 0, x, 1120), fill="#172e40", width=2)
    for y in range(0, 1120, 80):
        draw.line((0, y, 1600, y), fill="#172e40", width=2)
    for entry in sorted(entries, key=lambda r: r["shape"] == "line"):
        points = [
            (800 + int((x - cx) * scale), 560 - int((y - cy) * scale))
            for x, y in entry["vertices"]
        ]
        if entry["shape"] == "line":
            a, b = (
                dict.fromkeys(points)
                if len(set(points)) == 2
                else (points[0], points[-1])
            )
            draw.line((a, b), fill="#ffcc66", width=7)
            for p in (a, b):
                draw.circle(p, 11, fill="#ffcc66")
        else:
            rgb = {"all": (255, 111, 98), "mop": (85, 163, 255)}.get(
                entry["restriction"], (168, 175, 185)
            )
            if entry.get("is_wall"):
                rgb = (255, 204, 102)
            draw.polygon(points, fill=(*rgb, 64), outline=(*rgb, 255), width=5)
    buf = io.BytesIO()
    image.resize((800, 560), Image.Resampling.LANCZOS).save(buf, "PNG")
    return buf.getvalue()

"""One private trajectory in memory, indexed samples. No interpolation across gaps."""

import base64
import json
from datetime import datetime, timezone

from .coverage import draw_map


class Trace:
    def __init__(self):
        self.reference = None
        self.room_conflict = False
        self.departure = False
        self.zones = []
        self.zone_update = None
        self.key = None
        self.points = {}
        self.updated = None
        self.size = 0
        self.blocks = 0
        self.rejected = 0
        self.summary = {}
        self.paths = 0
        self.overlaps = 0
        self.resets = 0
        self.gaps = []
        self.first = 0

    def ingest(self, raw):
        try:
            if not isinstance(raw, str) or len(raw) > 1000000:
                raise ValueError
            obj = json.loads(
                raw
                if raw.lstrip().startswith("{")
                else base64.b64decode(raw, validate=True)
            )
            if obj.get("infoType") != 21011 or obj.get("message") != "ok":
                return
            d = obj["data"]
            key, i, n, end, pts = (
                d[k]
                for k in (
                    "pathID",
                    "startPos",
                    "pointCounts",
                    "totalPoints",
                    "posArray",
                )
            )
            if not all(type(a) is int for a in (key, i, n, end)) or not isinstance(
                pts, list
            ):
                raise ValueError
            if not (0 <= i <= i + n <= end <= 30000 and len(pts) == n):
                raise ValueError
            if any(
                not isinstance(p, list)
                or len(p) != 2
                or any(type(v) is not int or abs(v) >= 10000000 for v in p)
                for p in pts
            ):
                raise ValueError
            if self.key != key:
                self.paths += 1
                self.key = key
                self.first = i
                self.gaps = []
                self.overlaps = 0
                self.points = {}
                self.size = 0
                self.updated = None
            pairs = {j: tuple(pt) for j, pt in enumerate(pts, i)}
            if any(j in self.points and self.points[j] != p for j, p in pairs.items()):
                if i != 0:
                    raise ValueError
                self.resets += 1
                self.points = {}
                self.gaps = []
                self.first = 0
                self.size = 0
            self.blocks += 1
            # Missing positions are half-open intervals. Never draw artificial joins.
            if end > self.size:
                if self.gaps and self.gaps[-1][1] == self.size:
                    self.gaps[-1] = (self.gaps[-1][0], end)
                else:
                    self.gaps.append((self.size, end))
                self.size = end
            if n:
                kept = []
                for lo, hi in self.gaps:
                    if hi <= i or lo >= i + n:
                        kept.append((lo, hi))
                        continue
                    if lo < i:
                        kept.append((lo, i))
                    if hi > i + n:
                        kept.append((i + n, hi))
                self.gaps = kept
            before = len(self.points)
            self.points.update(pairs)
            count = len(self.points)
            self.overlaps += n - (count - before)
            if count != before:
                self.updated = datetime.now(timezone.utc)
            self.summary = {
                "punkte": count,
                "gemeldet": self.size,
                "fehlend": self.size - count,
                "luecken": len(self.gaps),
                "anfang_fehlt": bool(self.gaps and self.gaps[0][0] == 0),
                "abdeckung_prozent": round(100 * count / self.size, 1)
                if self.size
                else None,
            }
        except (ValueError, TypeError, AttributeError, RecursionError, KeyError):
            self.rejected += 1

    def set_zones(self, zones):
        if zones != self.zones:
            self.zones = zones
            self.zone_update = datetime.now(timezone.utc)

    def reference_state(self):
        if self.room_conflict:
            return "different_rooms"
        if self.reference is None:
            return "not_configured"
        return self.reference.match(sorted(self.points.copy().items()), self.departure)

    def render(self):
        points = sorted(self.points.copy().items())
        if self.reference is not None and not self.room_conflict:
            mode = self.reference.match(points, self.departure)
            if mode in ("estimated_overlay", "reference"):
                return self.reference.render(points)
        return draw_map(points, self.zones)

    def checks(self):
        from statistics import median

        points = self.points.copy()
        steps = [
            (j, (x - points[j - 1][0]) ** 2 + (y - points[j - 1][1]) ** 2)
            for j, (x, y) in points.items()
            if j - 1 in points and points[j - 1] != (x, y)
        ]
        if len(steps) < 20:
            return {"spruenge_geprueft": False}
        threshold = 100 * median(length for _, length in steps)
        jumps = sorted(j for j, length in steps if length > threshold)
        return {
            "spruenge_geprueft": True,
            "sprung_kandidaten": len(jumps),
            "indizes": jumps[:20],
        }

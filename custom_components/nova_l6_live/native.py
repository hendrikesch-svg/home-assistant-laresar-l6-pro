"""Read L6 archive and 20004 files in memory. All coordinates in mm."""

import base64
import gzip
import io
import json
import math
import struct
import tarfile
from collections import Counter

from .mapping import zone_list
from .reports import areas, geometry


def check(ok):
    if not ok:
        raise ValueError("Invalid L6 file")


def unpack(src, n):
    """Raw LZ4 block with an explicit output bound."""
    check(0 < n <= 4000000 and len(src) <= 2000000)
    out = bytearray()
    i = 0

    def length(k):
        nonlocal i
        if k == 15:
            while True:
                b = src[i]
                i += 1
                k += b
                if b < 255:
                    break
        return k

    while i < len(src):
        token = src[i]
        i += 1
        size = length(token >> 4)
        check(i + size <= len(src) and len(out) + size <= n)
        out.extend(src[i : i + size])
        i += size
        if i == len(src):
            break
        distance = src[i] + 256 * src[i + 1]
        i += 2
        check(0 < distance <= len(out))
        size = length(token & 15) + 4
        check(len(out) + size <= n)
        pattern = out[len(out) - distance : len(out) - distance + size]
        out.extend((pattern * ((size + distance - 1) // distance))[:size])
    check(len(out) == n)
    return bytes(out)


def members(blob):
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as f:
        raw = f.read(8000001)
    check(len(raw) <= 8000000)
    files = {}
    pos = 0
    for _ in range(96):
        header = raw[pos : pos + 512]
        if header == bytes(512):
            return files
        item = tarfile.TarInfo.frombuf(header, "utf8", "strict")
        name = item.name.removeprefix("./")
        pos += 512
        check(
            item.type in (b"0", b"\x00")
            and 0 <= item.size <= len(raw) - pos
            and "/" not in name
            and name not in files
        )
        files[name] = raw[pos : pos + item.size]
        pos += ((item.size + 511) // 512) * 512
    raise ValueError


def arch(blob):
    f = members(blob)
    area = json.loads(f["AreaSetting"])
    seg = f["segMapFram"]
    size, rawsize = struct.unpack_from("<II", seg, 4)
    check(size == len(seg) - 8)
    frame = unpack(seg[12:], rawsize)
    w, h, unit, x0, y0, n = struct.unpack_from("<IIfffI", frame, 28)
    check(
        10 <= w <= 4096
        and 10 <= h <= 4096
        and w * h == n
        and w > 0
        and h > 0
        and len(frame) == n + 53
        and abs(unit - 0.05) < 1e-6
    )
    check(struct.unpack_from("<I", frame, 20)[0] == area["mapId"])
    cells = frame[52 : 52 + n]
    # Reduce the robot's oversized sparse canvas before rendering.
    ids = {a["id"] for a in area["autoAreaValue"]}
    xx = []
    yy = []
    for y in range(h):
        line = cells[y * w : (y + 1) * w]
        hit = [x for x, c in enumerate(line) if c in ids]
        if hit:
            xx.extend((hit[0], hit[-1]))
            yy.append(y)
    left, right = min(xx) - 9, max(xx) + 10
    low, high = min(yy) - 9, max(yy) + 10
    check(
        0 <= left < right <= w
        and 0 <= low < high <= h
        and max(right - left, high - low) <= 600
    )
    grid = [cells[y * w + left : y * w + right] for y in reversed(range(low, high))]
    origin = (-round(x0 * 20) - left, high - 1 + round(y0 * 20))
    charger = struct.unpack_from("<dd", f["Charger"], 1)
    pts = []
    if "PathAndPos" in f:
        path = f["PathAndPos"]
        count = struct.unpack_from("<I", path, 24)[0]
        if count <= 30000 and len(path) == 61 + 8 * count:
            pts = list(struct.iter_unpack("<ii", path[28 : 28 + count * 8]))
    return area, grid, origin, [v * 1000 for v in charger], pts


def record(blob):
    packet = json.loads(blob)
    check(packet["infoType"] == 20004)
    d = packet["data"]
    w, h = d["width"], d["height"]
    check(
        type(w) is int
        and type(h) is int
        and 10 <= w <= 600
        and 10 <= h <= 600
        and d["resolution"] == 0.05
    )
    packed = base64.b64decode(d["map"], validate=True)
    check(len(packed) == d["lz4_len"])
    raw = unpack(packed, w * h)
    grid = [raw[i * w : i * w + w] for i in reversed(range(h))]
    origin = (-round(d["x_min"] * 20), h - 1 + round(d["y_min"] * 20))
    area = dict(autoAreaValue=d["autoAreaValue"], mapId=d["mapID"], value=d["area"])
    return area, grid, origin, d["chargeHandlePos"], []


def decode(blob, other=None):
    if blob.startswith(b"{") and other and other.startswith(bytes([31, 139])):
        blob, other = other, blob
    archive = blob.startswith(bytes([31, 139]))
    area, grid, origin, station, pts = arch(blob) if archive else record(blob)
    if other and other.lstrip().startswith(b"{") and archive:
        # Keep the archive self-contained if the companion belongs to another floor.
        try:
            a, g, o, _, _ = record(other)
            if a["mapId"] == area["mapId"]:
                dx, dy = [round(x - y) for x, y in zip(origin, o)]
                same = all(
                    0 <= y + dy < len(grid)
                    and 0 <= x + dx < len(grid[0])
                    and grid[y + dy][x + dx] == v
                    for y, line in enumerate(g)
                    for x, v in enumerate(line)
                    if 0 < v < 127
                )
                if same:
                    grid, origin = g, o
        except Exception:
            pass
    rows = areas(area)
    check(rows and len(rows) <= 9)
    counts = Counter(b"".join(grid))
    ids = sorted((r["id"] for r in rows), key=lambda k: (-counts[k], k))
    check(all(0 < i < 127 and counts[i] for i in ids))
    if len(ids) == 4:
        ids[1], ids[2] = ids[2], ids[1]
    labels = {r["id"]: r.get("name", str(r["id"])) for r in rows}
    rooms = []
    for k in ids:
        pixels = [
            (x, y) for y, line in enumerate(grid) for x, v in enumerate(line) if v == k
        ]
        cx, cy = [sum(p) / len(p) for p in zip(*pixels)]
        rooms.append(
            [labels[k], *min(pixels, key=lambda v: (v[0] - cx) ** 2 + (v[1] - cy) ** 2)]
        )

    def project(p):
        return [origin[0] + p[0] / 50, origin[1] - p[1] / 50]

    dock = project(station)
    start = [dock[0] + 6.5, dock[1]]
    if pts and math.dist(pts[-1], station) < 520 and math.dist(pts[-1], station) > 130:
        start = project(pts[-1])
    lut = {k: str(i + 1) for i, k in enumerate(ids)}
    lut[0] = "."
    data = dict(
        version=1,
        native=True,
        grid=["".join(lut.get(v, "0") for v in line) for line in grid],
        origin=origin,
        units=50,
        station=dock,
        start=start,
        room_ids=ids,
        rooms=rooms,
        full_scan=True,
    )
    zones = zone_list(area, geometry)
    if zones is not None:
        data["native_zones"] = zones
    if any(
        not (-5 <= x < len(grid[0]) + 5 and -5 <= y < len(grid) + 5)
        for x, y in map(project, pts)
    ):
        pts = []
    return data, list(enumerate(pts))

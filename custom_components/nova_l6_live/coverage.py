"""Per-path coverage estimate in device coordinates. No cross-floor accumulation."""

import io
from math import hypot

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Empirical brush stroke in path units, for display only.
RADIUS = 145
MAX_STEP = 450


def segments(points):
    prev = last = None
    for i, p in points:
        if (
            prev is not None
            and i == prev + 1
            and hypot(p[0] - last[0], p[1] - last[1]) <= MAX_STEP
        ):
            yield last, p
        prev, last = i, p


def draw_map(points, zones):
    if not points:
        return None
    coords = [p for _, p in points] + [v for zone in zones for v in zone["vertices"]]
    xs, ys = zip(*coords)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    scale = min(
        1.05,
        1460 / (max(xs) - min(xs) + 2 * RADIUS),
        880 / (max(ys) - min(ys) + 2 * RADIUS),
    )

    def pos(p):
        return round(800 + (p[0] - cx) * scale), round(508 - (p[1] - cy) * scale)

    image = Image.new("RGB", (1600, 1120), "#f4f7fa")
    draw = ImageDraw.Draw(image)
    for x in range(40, 1600, 56):
        for y in range(28, 1010, 56):
            draw.circle((x, y), 2, fill="#dbe4ed")
    # Render a swept disk around received samples, never a hull of the room.
    mask = Image.new("L", image.size)
    brush = ImageDraw.Draw(mask)
    radius = max(3, round(RADIUS * scale))
    pairs = [(pos(a), pos(b)) for a, b in segments(points)]
    for a, b in pairs:
        brush.line((a, b), 255, 2 * radius)
    for _, p in points:
        brush.circle(pos(p), radius, 255)
    image.paste("#206794", mask=mask.filter(ImageFilter.MaxFilter(7)))
    image.paste("#388ec7", mask=mask)
    layer = ImageDraw.Draw(image, "RGBA")
    colors = {
        "all": ("#e75d4d", (231, 93, 77, 65)),
        "mop": ("#7653d6", (118, 83, 214, 55)),
    }
    for zone in zones:
        outline, fill = colors[zone["restriction"]]
        if zone.get("is_wall") and len(zone["vertices"]) == 4:
            pts = [pos(v) for v in zone["vertices"]]

            def mid(i):
                a, b = pts[i], pts[(i + 1) % 4]
                return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

            a, b = max(
                ((mid(i), mid(i + 2)) for i in (0, 1)),
                key=lambda pair: hypot(
                    pair[0][0] - pair[1][0], pair[0][1] - pair[1][1]
                ),
            )
            length = max(1, hypot(b[0] - a[0], b[1] - a[1]))

            def at(t):
                return tuple(u + (v - u) * min(t / length, 1) for u, v in zip(a, b))

            for t in range(0, int(length) + 1, 32):
                layer.line([at(t), at(t + 20)], fill=outline, width=7)
            continue
        layer.polygon(
            [pos(v) for v in zone["vertices"]], fill=fill, outline=outline, width=5
        )
    for a, b in pairs:
        draw.line((a, b), fill="#effaff", width=4)
    if points[0][0] == 0:
        draw.circle(pos(points[0][1]), 16, fill="#ffba47", outline="white", width=4)
    marker = pos(points[-1][1])
    draw.circle(marker, 27, fill="#123853", outline="white", width=5)
    draw.circle(marker, 10, fill="#61e2dc")
    draw.line((60, 1000, 1540, 1000), fill="#d6e0e9", width=2)
    font = ImageFont.load_default(size=30)

    def key(x, text, color):
        draw.circle((x, 1058), 12, fill=color)
        draw.text((x + 25, 1058), text, anchor="lm", font=font, fill="#26465c")

    key(78, "Fahrbereich (ca.)", "#388ec7")
    if points[0][0] == 0:
        key(494, "Start", "#ffba47")
    key(696, "Letzter Punkt", "#123853")
    for kind, x, label in (("all", 1030, "Gesperrt"), ("mop", 1260, "Wischverbot")):
        if any(z["restriction"] == kind for z in zones):
            key(x, label, colors[kind][0])
    out = io.BytesIO()
    image.resize((800, 560), Image.Resampling.LANCZOS).save(out, "PNG")
    return out.getvalue()

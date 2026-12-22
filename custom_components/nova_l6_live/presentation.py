"""Presentation of device measurements only. No robot commands or network calls."""

import io
from datetime import datetime

from homeassistant.util import dt as dt_util
from PIL import Image, ImageDraw, ImageFont

from .l6 import STATES


def date_label(when):
    if not when:
        return ""
    return dt_util.as_local(datetime.fromisoformat(when)).strftime("%d.%m.%Y · %H:%M")


def display(value, unit):
    if type(value) not in (int, float):
        return "–"
    return f"{value:g} {unit}".replace(".", ",")


def duration(seconds):
    if type(seconds) is not int or seconds < 0:
        return "–"
    minutes, seconds = divmod(seconds, 60)
    if seconds and minutes:
        return f"{minutes} min {seconds} s"
    if not minutes:
        return f"{seconds} s"
    return f"{minutes} min"


def summary(run):
    if not run:
        return {}
    return {
        "reinigungsart": STATES.get(run.get("modus"), "Reinigung"),
        "beendet_mit": STATES.get(run.get("abschluss"), "Unbekannt"),
        "dauer": duration(run.get("sekunden")),
        "flaeche": display(run.get("flaeche_m2"), "m²"),
        "fahrpunkte": f"{run['punkte']} von {run['gemeldet']}"
        if "punkte" in run and "gemeldet" in run
        else "Keine Spur",
    }


def map_name(mode):
    if mode in ("estimated_overlay", "reference"):
        return "Referenzkarte"
    return "Geschätzte Fahrfläche"


def caption(mode):
    return {
        "estimated_overlay": "Fahrspur auf passender Referenz",
        "reference": "Referenz ohne Fahrt",
        "different_rooms": "Andere Raumaufteilung",
        "outside_reference": "Strecke außerhalb der Referenz",
        "different_start": "Abweichender Startpunkt",
        "unverified_start": "Start an der Station unbestätigt",
        "waiting_for_path": "Zu wenige Fahrpunkte",
        "not_configured": "Keine Referenz hinterlegt",
    }.get(mode, "Lokale Fahrspur")


def font(size, bold=False):
    try:
        return ImageFont.truetype(
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size
        )
    except OSError:
        return ImageFont.load_default(size=size)


def overview(raw, run, title, stamp, kind):
    """Frame the unmodified private image, including its original legend."""
    if not raw:
        return None
    with Image.open(io.BytesIO(raw)) as src:
        if src.width != 800 or src.height not in (560, 785):
            return raw
        base = src.convert("RGB")
    h = base.height
    image = Image.new("RGB", (800, h + 234), "#f3f7fa")
    image.paste(base, (0, 112))
    pen = ImageDraw.Draw(image)
    pen.rectangle((0, 0, 800, 111), fill="#102f42")
    pen.rounded_rectangle((24, 23, 30, 89), radius=3, fill="#57dbc5")
    pen.text((49, 37), title, font=font(30, True), anchor="lm", fill="white")
    pen.text((49, 79), stamp, font=font(21), anchor="lm", fill="#cce4ee")
    label = map_name(kind)
    face = font(20, True)
    x = 775 - pen.textlength(label, font=face)
    pen.text((x, 57), label, font=face, anchor="lm", fill="#77e6ce")
    y = h + 112
    pen.rectangle((0, y, 800, y + 122), fill="#ffffff")
    pen.line((0, y, 800, y), fill="#cddfe9", width=2)
    for x in (245, 552):
        pen.line((x, y + 22, x, y + 100), fill="#d8e6ec", width=2)
    fields = [
        (122, "Fläche", display(run.get("flaeche_m2"), "m²")),
        (398, "Reinigungszeit", duration(run.get("sekunden"))),
        (
            676,
            "Akku bei Ende" if run.get("ende") else "Akku",
            display(run.get("akku_prozent"), "%"),
        ),
    ]
    for x, name, value in fields:
        pen.text((x, y + 36), name, anchor="mm", fill="#426277", font=font(21))
        face = font(30, True)
        if pen.textlength(value, font=face) > 275:
            face = font(24, True)
        pen.text((x, y + 80), value, anchor="mm", fill="#102f42", font=face)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def completed(raw, run):
    return (
        overview(
            raw,
            run,
            "Letzte Reinigung",
            date_label(run.get("ende")),
            run.get("ansicht", "legacy"),
        )
        if run.get("ansicht")
        else raw
    )

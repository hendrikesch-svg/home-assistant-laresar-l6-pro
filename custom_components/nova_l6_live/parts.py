"""Local service markers. Never reset a device counter or infer remaining life."""

from datetime import datetime, timezone

from homeassistant.exceptions import HomeAssistantError

PARTS = ("filter", "side_brush", "main_brush")


LIMIT = {"filter": 150, "side_brush": 150, "main_brush": 300}


def mark_part(hass, c, part, hours=None):
    entry = c.config_entry
    current = c.data.get("total_clean_time")
    if (
        part not in PARTS
        or not c.last_update_success
        or not c.data.get("source", "").startswith("LAN")
        or type(current) is not int
        or current < 0
    ):
        raise HomeAssistantError("Kein gültiger LAN-Gesamtzähler verfügbar.")
    if hours is not None and (type(hours) not in (int, float) or not 0 <= hours <= LIMIT[part]):
        raise HomeAssistantError("Reststunden liegen außerhalb des zulässigen Bereichs.")
    markers = dict(entry.options.get("part_markers", {}))
    markers[part] = {
        "seconds": current,
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if hours is not None:
        markers[part]["remaining"] = hours
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "part_markers": markers}
    )
    c.async_update_listeners()


def parts(c):
    result = {}
    current = c.data.get("total_clean_time")
    for part, baseline in c.config_entry.options.get("part_markers", {}).items():
        if (
            part not in PARTS
            or not isinstance(baseline, dict)
            or type(baseline.get("seconds")) is not int
        ):
            continue
        row = result[part] = {"marked_utc": baseline.get("utc")}
        if type(current) is not int or not c.last_update_success or not c.data.get("source", "").startswith("LAN"):
            row["status"] = "missing_counter"
        elif current < baseline["seconds"]:
            row["status"] = "counter_decreased"
        else:
            elapsed = (current - baseline["seconds"]) / 3600
            if "remaining" in baseline:
                remaining = max(0, baseline["remaining"] - elapsed)
                row.update(estimated_hours=round(remaining, 2), estimated_percent=round(100 * remaining / LIMIT[part], 1),
                           initial_hours=baseline["remaining"], hours_since_entry=round(elapsed, 2))
            else:
                row["hours_since_service"] = round(elapsed, 2)
    return result

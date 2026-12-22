"""Decode device-local seconds without applying a second timezone offset."""


def clock(seconds):
    if type(seconds) is not int or not 0 <= seconds < 86400:
        return None
    hour, rest = divmod(seconds, 3600)
    minute, second = divmod(rest, 60)
    return f"{hour:02}:{minute:02}:{second:02}"


def schedules(data):
    entries = data.get("value")
    if not isinstance(entries, list) or len(entries) > 64:
        return None
    result = []
    for row in entries:
        if not isinstance(row, dict):
            return None
        start = clock(row.get("startTime"))
        end = clock(row.get("endTime"))
        if start is None or end is None:
            return None
        output = dict(start=start)
        if type(row.get("cleanMode")) is int:
            output["kind"] = "cleaning"
            if row["endTime"]:
                output["end"] = end
            if row.get("workNoisy") in ("quiet", "auto", "strong", "max"):
                output["fan"] = row["workNoisy"]
            tags = row.get("segmentTagIds")
            if (
                isinstance(tags, list)
                and len(tags) <= 64
                and all(
                    isinstance(t, str)
                    and t.isascii()
                    and t.isdigit()
                    and 0 < len(t) <= 6
                    for t in tags
                )
            ):
                output["segment_tags"] = tags
        elif (
            "cleanMode" not in row
            and "segmentTagIds" not in row
            and row["endTime"] != row["startTime"]
        ):
            output.update(
                kind="quiet_window_candidate",
                end=end,
                overnight=row["endTime"] < row["startTime"],
            )
        else:
            output.update(kind="unclassified", end=end)
        for key in ("active", "unlock"):
            if type(row.get(key)) is bool:
                output[key + "_raw"] = row[key]
        period = row.get("period")
        if (
            isinstance(period, list)
            and len(period) <= 7
            and all(type(i) is int and 0 <= i <= 7 for i in period)
        ):
            output["period_raw"] = period
        result.append(output)
    return result


def time_label(report):
    """Describe only the latest packet. Omitted schedules may still exist."""
    if not report or report.get("entries") is None:
        return None
    entries = report["entries"]
    plans = [p for p in entries if p["kind"] == "cleaning"]
    windows = [p for p in entries if p["kind"] == "quiet_window_candidate"]
    if len(plans) > 1:
        return f"{len(plans)} Reinigungszeiten gemeldet"
    if plans:
        p = plans[0]
        if p.get("active_raw") is False:
            return "Aus · " + p["start"][:5]
        if p.get("active_raw") is True and set(p.get("period_raw", ())) in (
            set(range(7)),
            set(range(1, 8)),
        ):
            return "Täglich · " + p["start"][:5]
        return "Reinigung · " + p["start"]
    if len(windows) == 1 and len(entries) == 1:
        if windows[0].get("active_raw") is False:
            return "Ruhezeit aus"
        return f"Ruhezeit · {windows[0]['start'][:5]}–{windows[0]['end'][:5]}"
    if not entries:
        return "Leere Meldung"
    return "Kein Reinigungsstart gemeldet"


def time_details(report):
    if not report:
        return {}
    labels = {
        "quiet": "Leicht",
        "auto": "Normal",
        "strong": "Stark",
        "max": "Sehr stark",
    }
    plans = []
    periods = []
    for row in report.get("entries") or []:
        if row["kind"] == "cleaning":
            item = {"start": row["start"]}
            if "active_raw" in row:
                item["aktiv"] = row["active_raw"]
            if row.get("fan") in labels:
                item["saugstärke"] = labels[row["fan"]]
            if "segment_tags" in row:
                item["raumanzahl"] = len(row["segment_tags"])
            if "period_raw" in row:
                item["tagcodes"] = row["period_raw"]
            plans.append(item)
        elif row["kind"] == "quiet_window_candidate":
            periods.append(
                {
                    "aktiv": row.get("active_raw"),
                    "von": row["start"],
                    "bis": row["end"],
                    "über_mitternacht": row["overnight"],
                }
            )
    return {
        "empfangen_utc": report["utc"],
        "reinigungszeiten": plans,
        "ruhefenster": periods,
    }

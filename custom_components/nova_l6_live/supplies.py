"""L6 Pro 000003h5i8. Device counters are independent of HA service markers."""

from datetime import datetime, timezone

SUPPLIES = {
    119: ("Seitenbürste", 540000, "resetsidebrush"),
    120: ("Hauptbürste", 1080000, "resetmainbrush"),
    121: ("Filter", 540000, "resetfilter"),
}
RESET = {"Reset " + name: dp for dp, (name, _, _) in SUPPLIES.items()}
REQUEST = {"Karte": "map", "Fahrspur": "path", "Karte und Fahrspur": "both"}
CLEAR = "Keine Auswahl"


def valid(dp, value):
    return dp in SUPPLIES and type(value) is int and 0 <= value <= SUPPLIES[dp][1]


def percent(dp, raw):
    if valid(dp, raw):
        return round(100 * raw / SUPPLIES[dp][1], 2)
    return None


def accept_map(stream, value):
    """Recognize a complete 20004 object. Never change the private reference."""
    if not isinstance(value, str) or not 100 <= len(value) <= 1000000:
        return
    import base64
    import json
    from .native import decode
    from .reference import Reference

    try:
        raw = value.lstrip().encode()
        if not raw.startswith(b"{"):
            raw = base64.b64decode(raw, validate=True).lstrip()
        if not raw.startswith(b"{") or b"20004" not in raw or b'"lz4_len"' not in raw:
            return
        packet = json.loads(raw)
        if packet.get("infoType") != 20004 or packet.get("message", "ok") != "ok":
            return
        ref = Reference(decode(raw)[0])
        stream.lan_map = (ref, datetime.now(timezone.utc))
    except Exception:
        return

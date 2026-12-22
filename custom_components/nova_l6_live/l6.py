"""Provisional, read-only interpretations. Reject identifiers and arbitrary strings."""

STATES = {
    "idle": "Bereit",
    "standby": "Bereit",
    "dormant": "Ruhemodus",
    "sleep": "Ruhemodus",
    "sweep": "Saugen",
    "mop": "Wischen",
    "areaing": "Bereichsreinigung",
    "totaling": "Gesamtreinigung",
    "pointing": "Punktreinigung",
    "curpointing": "Fleckenreinigung",
    "selectroom": "Raumreinigung",
    "remotectl": "Fernsteuerung",
    "pause": "Pausiert",
    "paused": "Pausiert",
    "tocharge": "Rückkehr",
    "goto_charge": "Rückkehr",
    "chargring": "Lädt",
    "charging": "Lädt",
    "fullcharge": "Voll geladen",
    "charge_done": "Voll geladen",
    "fault": "Fehler",
    "error": "Fehler",
    "cleaning": "Reinigung",
    "smart_clean": "Reinigung",
}
ACTIVITY = {
    "Raumreinigung": "cleaning",
    "Bereit": "idle",
    "Ruhemodus": "idle",
    "Saugen": "cleaning",
    "Wischen": "cleaning",
    "Bereichsreinigung": "cleaning",
    "Gesamtreinigung": "cleaning",
    "Punktreinigung": "cleaning",
    "Fleckenreinigung": "cleaning",
    "Reinigung": "cleaning",
    "Pausiert": "paused",
    "Rückkehr": "returning",
    "Fehler": "error",
}
LIMITS = {
    106: ("battery", 100),
    107: ("run_time", 86400),
    108: ("area", 10000),
    114: ("volume", 10),
    122: ("fault", 2147483647),
}
ENUMS = {
    136: ("empty_frequency", {"0","1","2","3"}),
    104: (
        "program",
        set(
            "smart pose zone backcharge curpointing selectroom standby chargego auto stop pause wall_follow spiral random partial_bow room mop".split()
        ),
    ),
    105: ("state_code", STATES),
    109: (
        "fan",
        set(
            "quiet auto strong max mop normal low high gentle silent turbo off standard powerful".split()
        ),
    ),
    110: ("water", set("close low mid high off middle normal small large".split())),
}
FLAGS = {
    141: "mop_only",
    144: "custom_rooms",
    102: "pause_signal",
    113: "quiet_signal",
    137: "boost_signal",
    138: "mop_signal",
    139: "y_signal",
    142: "depth_signal",
}


def parse(n, v):
    if n in LIMITS and type(v) is int:
        key, limit = LIMITS[n]
        if 0 <= v <= limit:
            return {key: v}
    if n in ENUMS and type(v) is str and len(v) <= 24 and v.isascii():
        key, allowed = ENUMS[n]
        code = v.lower()
        if code in allowed:
            if n == 105:
                return {key: code, "operating": STATES[code]}
            return {key: code}
    if n in FLAGS and type(v) is bool:
        return {FLAGS[n]: "Ein" if v else "Aus"}
    return {}

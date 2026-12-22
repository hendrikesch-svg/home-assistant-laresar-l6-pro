"""Bounded DP 127 metadata. No coordinates, arbitrary keys, file links or names."""

import base64
import json
from datetime import datetime, timezone

FIELDS = set(
    """
mapid maplist maps mapname mapdata mapfile mapurl fileurl filepath filetype
roomid roomids roomlist rooms segmentid segmentids segmentlist autoareavalue
areaid areaids arealist area areas selectroom selectrooms selectedrooms
zone zones zonelist forbidden forbiddenarea forbiddenareas forbiddenzone
forbiddenzones restrictedarea restrictarea virtualwall virtualwalls walllist
nowipe nowipearea nomop nomopzone nomoparea wetarea moparea mopzone
sweeparea cleanarea cleanareas region regions vertexs vertices points
coordinates polygon rect rectangle cleanorder cleantype active mode
""".split()
)
ID_FIELDS = {
    "roomid",
    "roomids",
    "segmentid",
    "segmentids",
    "areaid",
    "areaids",
    "selectroom",
    "selectrooms",
    "selectedrooms",
}


def describe_packet(value, aliases):
    if not isinstance(value, str) or len(value) > 65536:
        return None
    try:
        packet = json.loads(
            value
            if value.lstrip().startswith("{")
            else base64.b64decode(value, validate=True)
        )
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(packet, dict):
        return None
    kind = packet.get("infoType")
    if type(kind) is not int or not 1 <= kind <= 99999:
        kind = None
    if kind in (21002, 21019):
        return None
    fields, refs, ids = {}, set(), {}
    todo = [packet]
    for _ in range(160):
        if not todo:
            break
        row = todo.pop()
        if isinstance(row, list):
            todo.extend(x for x in row[:16] if isinstance(x, dict))
            continue
        if not isinstance(row, dict):
            continue
        for key, v in row.items():
            name = key.lower().replace("_", "")
            if name in FIELDS:
                fields[name] = len(v) if isinstance(v, list) else type(v).__name__
                if name == "mapid" and type(v) in (str, int) and str(v) in aliases:
                    refs.add(aliases[str(v)])
                if name in ID_FIELDS:
                    seq = v if isinstance(v, list) else [v]
                    if 0 < len(seq) <= 64 and all(
                        type(i) is int and 0 <= i <= 65535 for i in seq
                    ):
                        ids[name] = sorted(set(ids.get(name, []) + seq))[:64]
            if isinstance(v, (dict, list)) and len(todo) < 128:
                todo.append(v)
    if not fields and kind not in (None, 21030, 21031, 30000):
        return None
    return {
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "type": kind,
        "map_aliases": sorted(refs),
        "fields": fields,
        "candidate_ids": ids,
    }


def public_report(report):
    return {k: v for k, v in report.items() if k != "candidate_ids"}

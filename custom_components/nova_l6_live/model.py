"""One exact product. Never publish raw Tuya payloads or credentials."""

import ipaddress
import re
from dataclasses import dataclass, field

from .l6 import parse

DOMAIN = "nova_l6_live"
PRIVATE_NETWORKS = tuple(
    ipaddress.IPv4Network(cidr)
    for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
PRODUCT = "kl9xqn4whapfiear"
FIELDS = {
    1: "power",
    2: "power_go",
    3: "mode",
    13: "seek",
    116: "total_clean_time",
    117: "total_clean_area",
    118: "clean_count",
    132: "device_info",
    135: "dust_collection",
}
MODES = {"standby": "idle", "smart": "cleaning", "chargego": "returning"}


@dataclass(frozen=True)
class Robot:
    id: str
    host: str
    local_key: str = field(repr=False)


def configured(data):
    target = data.get("device_id")
    host = data.get("host")
    key = data.get("local_key")
    if not isinstance(target, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", target):
        return None
    if not isinstance(key, str) or len(key) != 16 or not key.isascii() or not key.isprintable():
        return None
    if not isinstance(host, str):
        return None
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return None
    if not any(ip in net and ip not in (net.network_address, net.broadcast_address)
               for net in PRIVATE_NETWORKS):
        return None
    return Robot(target, str(ip), key)


def matches(reply, target):
    """Check a full status response before accepting a new LAN session."""
    if not isinstance(reply, dict) or "Err" in reply:
        return False
    if any(reply.get(k) not in (None, "", target) for k in ("devId", "gwId")):
        return False
    dps = reply.get("dps")
    return (isinstance(dps, dict)
            and all(bool(parse(n, dps.get(str(n)))) for n in (105, 106, 122))
            and type(dps.get("101")) is bool
            and type(dps.get("102")) is bool
            and type(dps.get("139")) is bool)


def values(data):
    out = {}
    if isinstance(data.get("mode"), str) and data["mode"] in MODES:
        out["mode"] = data["mode"]
    for name in ["total_clean_area", "total_clean_time", "clean_count"]:
        if type(data.get(name)) is int and 0 <= data[name] <= 2147483647:
            out[name] = data[name]
    for name in ["power_go", "dust_collection"]:
        if type(data.get(name)) is bool:
            out[name] = "true" if data[name] else "false"
    return out

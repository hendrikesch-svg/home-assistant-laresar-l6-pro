"""One exact product. Never publish raw Tuya payloads or credentials."""

import base64
import ipaddress
import json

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


def find(hass):
    matches = []
    for entry in hass.config_entries.async_entries("tuya"):
        if entry.state.value != "loaded":
            continue
        for dev in entry.runtime_data.manager.device_map.values():
            if dev.product_id == PRODUCT and dev.category == "sd" and dev.sub is False:
                matches.append(dev)
    return matches[0] if len(matches) == 1 else None


def host_for(dev):
    try:
        msg = json.loads(base64.b64decode(dev.status["device_info"], validate=True))
        if msg["infoType"] != 21019 or msg["message"] != "ok":
            return None
        ip = ipaddress.IPv4Address(msg["data"]["staIp"])
        if any(
            ip in block and ip not in (block.network_address, block.broadcast_address)
            for block in PRIVATE_NETWORKS
        ):
            return str(ip)
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def contract(dev):
    return dev.support_local is True and all(
        dev.local_strategy.get(n, {}).get("status_code") == name
        and dev.local_strategy[n].get("value_convert") == "default"
        for n, name in FIELDS.items()
    )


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

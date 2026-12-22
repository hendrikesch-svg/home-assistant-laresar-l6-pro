"""Optional, read-only Tuya map client. Never use Smart Life session credentials."""

import http.client
import io
import json
import logging
import re
import time
from datetime import datetime, timezone
from types import SimpleNamespace
from urllib.parse import urlsplit

from homeassistant.exceptions import HomeAssistantError
from homeassistant.requirements import async_process_requirements
from PIL import Image, ImageDraw

from .mapping import file_tag
from .model import DOMAIN, find

REGIONS = {"eu": "openapi.tuyaeu.com", "we": "openapi-weaz.tuyaeu.com"}
LIVE = "Aktuelle Karte"
LIMIT = 2_000_000


class MapIssue(Exception):
    """Fixed status only. Do not retain response text or signed links."""


def get_bytes(url, api_host=None, headers=None):
    if not isinstance(url, str) or len(url) > 8192 or not url.isascii():
        raise MapIssue("url_rejected")
    u = urlsplit(url)
    host = u.hostname or ""
    if (
        u.scheme != "https"
        or u.port not in (443, None)
        or u.username is not None
        or u.fragment
        or not re.fullmatch(r"[a-z0-9.-]+", host)
        or (
            host != api_host
            if api_host
            else not host.endswith(
                (
                    ".myqcloud.com",
                    ".tuyaeu.com",
                    ".tuya.com",
                    ".aliyuncs.com",
                    ".amazonaws.com",
                    ".tuyacn.com",
                )
            )
        )
    ):
        raise MapIssue("host_rejected")
    conn = http.client.HTTPSConnection(host, timeout=6)
    try:
        conn.request(
            "GET", u.path + ("?" + u.query if u.query else ""), headers=headers or {}
        )
        response = conn.getresponse()
        if response.status != 200:
            raise MapIssue("http_error")
        content = response.read(LIMIT + 1)
        if not content or len(content) > LIMIT:
            raise MapIssue("invalid_size")
        return content
    finally:
        conn.close()


class Transport:
    """Isolate API headers from storage downloads and suppress raw API errors."""

    def __init__(self, host):
        self.host = host
        self.token_reply = None

    def request(self, method, url, headers):
        if method != "GET":
            raise MapIssue("method_rejected")
        token_request = url == "https://" + self.host + "/v1.0/token?grant_type=1"
        if token_request and self.token_reply is not None:
            return self.token_reply
        data = json.loads(get_bytes(url, self.host, headers))
        if not isinstance(data, dict) or data.get("success") is not True:
            code = data.get("code") if isinstance(data, dict) else None
            raise MapIssue(
                "api_" + str(code)
                if type(code) is int and 0 <= code <= 99999999
                else "api_error"
            )
        reply = SimpleNamespace(json=lambda: data)
        if token_request:
            self.token_reply = reply
        return reply


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def render(layout, route=None):
    """Only combine the two files from a single response with equal map IDs."""
    if layout.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        with Image.open(io.BytesIO(layout), formats=("JPEG", "PNG")) as img:
            if img.width * img.height > 4000000:
                raise MapIssue("invalid_size")
            img.thumbnail((1200, 1200))
            return png(img.convert("RGB")), "image"
    if len(layout) < 24 or layout[0] not in (0, 1, 152) or len(layout) > 32768:
        raise MapIssue("unsupported_layout")
    w, h = (int.from_bytes(layout[i : i + 2], "big") for i in (4, 6))
    if not (1 <= w <= 1024 and 1 <= h <= 1024 and w * h <= 400000):
        raise MapIssue("unsupported_layout")
    from tuya_vacuum.const import pixel_types
    from tuya_vacuum.map import Layout, Path

    try:
        frame = Layout(layout)
        raw = bytes(frame._map_data_array)
        if len(raw) != w * h:
            raise ValueError
        palette = ["#2a9d8f", "#edb74a", "#4488ce", "#a581cd", "#d36f72", "#55adce"]
        table = pixel_types.v0 if frame.version == 0 else pixel_types.v1
        colors = {
            "inside_color": "#408fcc",
            "bg_color": "#f4f7fa",
            "wall_color": "#455a72",
            "charger": "#149e77",
        }
        colors.update({f"room_color_{i}": palette[i % len(palette)] for i in range(64)})
        rgb = [
            bytes.fromhex(colors.get(table.get(i), "#edf2f7")[1:]) for i in range(256)
        ]
        img = Image.frombytes("RGB", (w, h), b"".join(rgb[i] for i in raw))
        factor = min(8, 1200 / max(w, h))
        img = img.resize(
            (round(w * factor), round(h * factor)), Image.Resampling.NEAREST
        )
    except Exception:
        raise MapIssue("unsupported_layout") from None
    status = "layout"
    if route:
        status = "layout_only"
        try:
            if (
                len(route) < 13
                or len(route) > 32768
                or route[1:3] != layout[1:3]
                or not frame.id
            ):
                raise ValueError
            # Bound decompressed path before parsing it into point objects.
            if route[0] != 12 and int.from_bytes(route[11:13], "big"):
                from tuya_vacuum.lz4 import uncompress

                if len(uncompress(route[13:])) > 120000:
                    raise ValueError
            path = Path(route)
            pts = [
                (factor * (p["x"] + frame.origin_x), factor * (p["y"] + frame.origin_y))
                for p in path._path_data
            ]
            if len(pts) > 1 and all(
                0 <= x < img.width and 0 <= y < img.height for x, y in pts
            ):
                draw = ImageDraw.Draw(img)
                draw.line(pts, fill="white", width=3)
                draw.circle(pts[-1], 8, fill="#183954", outline="white", width=2)
                status = "layout_and_path"
        except Exception:
            pass
    return png(img), status


def records(api, root, tags=()):
    """Bounded read of each catalog. Never derive download IDs from LAN IDs."""
    found = {}
    for kind in ("collect_recode", "pic"):
        for query in (
            f"file_type={kind}&page_no=1&page_size=30",
            f"fileType={kind}&pageNo=1&pageSize=30",
        ):
            try:
                data = api.request("GET", root + "/list?" + query)["result"]["datas"]
                if not isinstance(data, list):
                    break
            except MapIssue as err:
                if err.args[0] in ("api_1004", "api_1106", "api_1001"):
                    raise
                if err.args[0] in (
                    "api_1100",
                    "api_1101",
                    "api_1002",
                    "api_1003",
                    "api_2009",
                ):
                    continue
                raise
            except (TypeError, KeyError):
                break
            for item in data[:30]:
                if not isinstance(item, dict):
                    continue
                key, t = item.get("id"), item.get("time")
                if type(key) is not int or not 0 < key < 2**63 or type(t) is not int:
                    continue
                if 946684800000 <= t <= 4102444800999:
                    t //= 1000
                if not 946684800 <= t <= 4102444800:
                    continue
                matches = {
                    v
                    for field in ("file_name", "fileName", "extend")
                    if (v := file_tag(item.get(field))) and tags.count(v) == 1
                }
                if key in found:
                    found[key][1].update(matches)
                else:
                    found[key] = (t, matches)
            break
    unique = {}
    for key, (_, matches) in found.items():
        for v in matches:
            unique.setdefault(v, set()).add(key)
    ranked = []
    for key, (t, matches) in found.items():
        matched = len(matches) == 1 and len(unique[next(iter(matches))]) == 1
        ranked.append((matched, t, key))
    options = {}
    for matched, t, key in sorted(ranked, reverse=True)[:10]:
        stamp = datetime.fromtimestamp(t, timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
        prefix = "Dateitreffer · " if matched else ""
        options[f"{prefix}{len(options) + 1} · {stamp}"] = key
    return options


def native_image(blob, route, archived):
    from .native import decode
    from .reference import Reference

    data, pts = decode(blob, route)
    ref = Reference(data)
    ref.archived = archived
    return ref.render(pts), "l6_path" if pts else "l6_map"


def archive_image(api, root, key):
    data = api.request("GET", root + f"/download?id={key}")["result"]
    blob = get_bytes(data["app_map"])
    route = None
    if data.get("robot_map") and not blob.startswith((b"\x89PNG", b"\xff\xd8")):
        try:
            route = get_bytes(data["robot_map"])
        except Exception:
            pass
    if blob.startswith((b"\x1f\x8b", b"{")):
        try:
            return native_image(blob, route, True)
        except Exception:
            raise MapIssue("invalid_l6_archive") from None
    return render(blob, route)


def fetch(config, target, record, catalog, tags=(), saved=None):
    if not re.fullmatch("[a-zA-Z0-9_-]{1,100}", target):
        raise MapIssue("invalid_device")
    if any(
        logging.getLogger(name).isEnabledFor(logging.DEBUG)
        for name in (
            "tuya_vacuum.tuya",
            "tuya_vacuum.map.layout",
            "tuya_vacuum.map.room",
        )
    ):
        raise MapIssue("debug_enabled")
    from tuya_vacuum.tuya import TuyaCloudAPI

    host = REGIONS[config["region"]]
    api = TuyaCloudAPI(
        "https://" + host, config["client_id"], config["client_secret"], Transport(host)
    )
    root = f"/v1.0/users/sweepers/file/{target}"
    listing = None
    if catalog:
        try:
            listing = records(api, root, tags)
        except MapIssue as err:
            return None, None, err.args[0]
        except Exception:
            return None, None, "fetch_failed"
    if saved is not None and listing:
        candidates = [
            k for label, k in listing.items() if label.startswith("Dateitreffer")
        ]
        if len(candidates) == 1:
            try:
                img, code = archive_image(api, root, candidates[0])
                if code.startswith("l6_"):
                    saved.append((img, "archive_" + code))
            except MapIssue as err:
                if err.args[0].startswith("api_"):
                    return listing, None, err.args[0]
            except Exception:
                pass
    try:
        if record is not None:
            result, status = archive_image(api, root, record)
            return listing, result, status
        else:
            data = api.request("GET", root + "/realtime-map")["result"]
            links = {}
            for part in data:
                kind = part.get("map_type")
                if type(kind) is int and kind in (0, 1):
                    if kind in links:
                        raise MapIssue("ambiguous_files")
                    links[kind] = part["map_url"]
            if 0 not in links:
                raise MapIssue("no_layout")
            blob = get_bytes(links[0])
            route = None
            if 1 in links:
                try:
                    route = get_bytes(links[1])
                except Exception:
                    pass
        try:
            if blob.startswith((b"\x1f\x8b", b"{")):
                try:
                    result, status = native_image(blob, route, False)
                except Exception:
                    raise MapIssue("invalid_l6_live") from None
            else:
                result, status = render(blob, route)
        except MapIssue as issue:
            if issue.args[0] == "unsupported_layout":
                return listing, None, "unsupported_layout_" + str(len(blob)) + "_bytes"
            raise
        return listing, result, status
    except MapIssue as err:
        return listing, None, err.args[0]
    except Exception:
        return listing, None, "fetch_failed"


class CloudMaps:
    def __init__(self, hass, entry, target):
        self.hass = hass
        self.entry = entry
        self.c = entry.runtime_data
        self.target = target
        self.config = entry.data.get("cloud_maps")
        self.status = "manual" if self.config else "disabled"
        self.listing = {}
        self.last_tags = ()
        self.archive = None
        self.live_status = None
        self.choice = LIVE
        self.updated = self.image = None
        self.last = self.last_list = None
        self.requests = 0
        self.busy = self.closed = self.ready = False

    def stop(self):
        self.closed = True

    def start(self):
        # No timers, startup fetches or credential checks, including on upgrade.
        self.entry.async_on_unload(self.stop)

    async def refresh(self, choice, *, force_catalog=False):
        if (
            self.closed
            or self.busy
            or not self.config
            or (choice != LIVE and choice not in self.listing)
        ):
            raise HomeAssistantError("Karte momentan nicht verfügbar.")
        if self.last is not None and time.monotonic() - self.last < 5:
            raise HomeAssistantError("Bitte fünf Sekunden warten.")
        self.busy = True
        self.last = time.monotonic()
        try:
            dev = find(self.hass)
            if (
                not dev
                or dev.id != self.target
                or self.config.get("target") != self.target
            ):
                raise MapIssue("device_changed")
            if not self.ready:
                await async_process_requirements(
                    self.hass,
                    DOMAIN + "_maps",
                    ["tuya-vacuum==0.1.10"],
                    is_built_in=False,
                )
                self.ready = True
            if self.closed:
                return
            tags = self.c.stream.extras.reports.maps.file_tags
            template = self.c.stream.template or self.c.stream.trace.reference
            if not tags and template and template.fingerprint:
                tags = (template.fingerprint,)
            saved = []
            catalog = choice == LIVE and (
                force_catalog
                or tags != self.last_tags
                or self.last_list is None
                or self.last - self.last_list >= 1800
            )
            self.requests += 1
            listing, image, status = await self.hass.async_add_executor_job(
                fetch,
                self.config,
                self.target,
                self.listing.get(choice),
                catalog,
                tags,
                saved,
            )
            if self.closed:
                return
            if listing is not None:
                self.listing = listing
                self.last_list = self.last
                self.last_tags = tags
            if choice == LIVE:
                self.live_status = status
                if catalog:
                    self.archive = saved[0] if saved else None
                if not image and self.archive:
                    image, status = self.archive
            self.image = image
            self.status = status
            self.choice = choice
            self.updated = datetime.now(timezone.utc) if image else None
        except Exception as err:
            self.image = self.updated = None
            self.status = err.args[0] if isinstance(err, MapIssue) else "fetch_failed"
        finally:
            self.busy = False
            if not self.closed:
                self.c.async_update_listeners()

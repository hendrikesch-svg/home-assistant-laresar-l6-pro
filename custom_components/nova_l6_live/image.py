"""Only the HA image API exposes the trace, never a public www file."""

from datetime import datetime

from homeassistant.components.image import ImageEntity
from homeassistant.const import EntityCategory

from .model import DOMAIN
from .presentation import caption, completed, date_label, overview, summary
from .sensor import Base


class Route(Base, ImageEntity):
    _attr_icon = "mdi:map-marker-path"
    _attr_name = "Fahrspur"
    _attr_unique_id = DOMAIN + "_trace"
    _attr_content_type = "image/png"

    def __init__(self, hass, c):
        ImageEntity.__init__(self, hass, verify_ssl=True)
        Base.__init__(self, c)
        self.trace = c.stream.trace

    @property
    def image_last_updated(self):
        h = self.coordinator.history
        if h.finished_trace and h.finished_trace == self.trace.updated and h.last:
            return max(
                datetime.fromisoformat(h.last["ende"]),
                self.trace.zone_update or h.finished_trace,
            )
        if self.trace.zone_update and self.trace.reference:
            return max(
                self.trace.updated or self.trace.reference.loaded,
                self.trace.zone_update,
            )
        if self.trace.updated and self.trace.zone_update:
            return max(self.trace.updated, self.trace.zone_update)
        return self.trace.updated or (
            self.trace.reference.loaded if self.trace.reference else None
        )

    @property
    def available(self):
        return super().available and (
            self.trace.updated is not None
            or (self.trace.reference is not None and not self.trace.room_conflict)
        )

    @property
    def extra_state_attributes(self):
        h = self.coordinator.history
        mode = self.trace.reference_state()
        return {
            "darstellung": caption(mode),
            **self.trace.summary,
            "kartenansicht": mode,
            "sperren_quelle": self.trace.reference.zone_source
            if mode in ("estimated_overlay", "reference")
            else None,
            "zonen_angezeigt": len(self.trace.zones)
            if mode not in ("estimated_overlay", "reference")
            else len(self.trace.reference.boxes)
            + len(self.trace.reference.walls)
            + len(self.trace.reference.polygons),
            "lauf_aktiv": bool(
                h.start
                and not h.at_base
                and self.trace.updated
                and self.trace.updated != h.before
            ),
        }

    async def async_image(self):
        c = self.coordinator
        t = self.trace
        h = c.history
        if not t.updated:
            return await self.hass.async_add_executor_job(t.render)
        mode = t.reference_state()
        if h.finished_trace == t.updated and h.last:
            run = {**h.last, "ansicht": mode}
            return await self.hass.async_add_executor_job(
                lambda: completed(t.render(), run)
            )
        data = c.data or {}
        title = "Fahrspur"
        active = h.start and not h.at_base and t.updated != h.before
        run = {}
        if active:
            title = data.get("operating") or "Reinigung"
            run = dict(
                flaeche_m2=data.get("area"),
                sekunden=data.get("run_time"),
                akku_prozent=data.get("battery"),
            )
        elif data.get("state_code") == "remotectl":
            title = "Fernsteuerung"
            run = dict(akku_prozent=data.get("battery"))
        stamp = date_label(t.updated.isoformat())
        return await self.hass.async_add_executor_job(
            lambda: overview(t.render(), run, title, stamp, mode) if run else t.render()
        )


class Saved(Route):
    _attr_name = "Letzte Fahrspur"
    _attr_unique_id = DOMAIN + "_saved_trace"
    _attr_icon = "mdi:map-clock-outline"

    @property
    def image_last_updated(self):
        from datetime import datetime

        h = self.coordinator.history
        return datetime.fromisoformat(h.last["ende"]) if h.png else None

    @property
    def available(self):
        return self.coordinator.history.png is not None

    @property
    def extra_state_attributes(self):
        last = self.coordinator.history.last
        return {**summary(last), **last}

    async def async_image(self):
        h = self.coordinator.history
        return await self.hass.async_add_executor_job(completed, h.png, dict(h.last))


class Zones(Route):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Zonen · Letzte Meldung"
    _attr_unique_id = DOMAIN + "_zone_snapshot"
    _attr_icon = "mdi:vector-polygon"

    @property
    def zones(self):
        return self.coordinator.stream.extras.reports.zone_reports

    @property
    def available(self):
        return self.coordinator.last_update_success and bool(self.zones.preview)

    @property
    def image_last_updated(self):
        return self.zones.updated

    @property
    def extra_state_attributes(self):
        rows = self.zones.preview or []
        return {
            "flächen": sum(r["shape"] == "polygon" for r in rows),
            "linien": sum(r["shape"] == "line" for r in rows),
            "teilmeldung": bool((self.zones.last or {}).get("nested")),
        }

    async def async_image(self):
        from .restrictions import render_zones

        return await self.hass.async_add_executor_job(
            render_zones, self.zones.preview or []
        )


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.cloud_maps.config:
        async_add_entities([Original(hass, entry.runtime_data)])
    if entry.data["lan"]:
        if entry.runtime_data.stream.trace.reference is not None:
            async_add_entities([ReferenceView(hass, entry.runtime_data)])
        async_add_entities(
            [
                Route(hass, entry.runtime_data),
                LanMap(hass, entry.runtime_data),
                Saved(hass, entry.runtime_data),
                Zones(hass, entry.runtime_data),
            ]
        )


class Original(Base, ImageEntity):
    _attr_name = "Karte · Tuya"
    _attr_icon = "mdi:map"
    _attr_unique_id = DOMAIN + "_cloud_map"
    _attr_content_type = "image/png"

    def __init__(self, hass, c):
        ImageEntity.__init__(self, hass, verify_ssl=True)
        Base.__init__(self, c)
        self.maps = c.cloud_maps

    @property
    def available(self):
        return self.maps.image is not None

    @property
    def image_last_updated(self):
        return self.maps.updated

    @property
    def extra_state_attributes(self):
        return {
            "quelle": "Archiv"
            if self.maps.status.startswith("archive_")
            else self.maps.choice,
            "status": self.maps.status,
        }

    async def async_image(self):
        return self.maps.image


class LanMap(Base, ImageEntity):
    _attr_name = "Karte · Letzter LAN-Empfang"
    _attr_icon = "mdi:map-outline"
    _attr_unique_id = DOMAIN + "_lan_map"
    _attr_content_type = "image/png"

    def __init__(self, hass, c):
        ImageEntity.__init__(self, hass, verify_ssl=True)
        Base.__init__(self, c)

    @property
    def available(self):
        return self.coordinator.stream.lan_map is not None

    @property
    def image_last_updated(self):
        item = self.coordinator.stream.lan_map
        return item[1] if item else None

    async def async_image(self):
        item = self.coordinator.stream.lan_map
        if item:
            return await self.hass.async_add_executor_job(item[0].render, [])


class ReferenceView(Route):
    """Separate, explicitly selected reference. Never changes the active map."""
    _attr_name = "Karte · Referenz"
    _attr_unique_id = DOMAIN + "_reference_view"
    _attr_icon = "mdi:map-outline"

    @property
    def available(self):
        return self.trace.reference is not None

    def snapshot(self):
        t = self.trace
        ref = t.reference
        points = sorted(t.points.copy().items())
        mode = "different_rooms" if t.room_conflict else ref.match(points, True)
        if mode != "estimated_overlay":
            points = []
        return ref, points

    @property
    def extra_state_attributes(self):
        _, points = self.snapshot()
        return {"darstellung": "Referenz mit geschätzter Spur · Standort ungeprüft"
                if points else "Gespeicherte Referenz ohne Spur · Standort ungeprüft"}

    async def async_image(self):
        ref, points = self.snapshot()
        return await self.hass.async_add_executor_job(ref.render, points)

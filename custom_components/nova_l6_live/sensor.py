from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .cleanup import OPTIONAL, TIMESTAMPS
from .extras import maintenance
from .model import DOMAIN
from .presentation import caption, summary
from .schedule import time_details, time_label

CANDIDATES = {
    "operating": ("Betriebszustand", 105),
    "battery": ("Akku", 106),
    "run_time": ("Reinigungszeit Rohwert", 107),
    "area": ("Reinigungsfläche Rohwert", 108),
    "fan": ("Saugstufe", 109),
    "water": ("Wasserstufe", 110),
    "volume": ("Lautstärke Rohwert", 114),
    "fault": ("Fehlercode Rohwert", 122),
    "program": ("Programm", 104),
    "pause_signal": ("Pause Signal", 102),
    "quiet_signal": ("Ruhezeiten (Signal)", 113),
    "boost_signal": ("Automatische Verstärkung Signal", 137),
    "mop_signal": ("Wischaufsatz Signal", 138),
    "y_signal": ("Intensivreinigung (Y-Modus)", 139),
}
NAMES = {
    **{k: v[0] for k, v in CANDIDATES.items()},
    "profil": "LAN-Profil",
    "dp5": "DP 5 Rohsignal",
    "dp6": "DP 6 Rohsignal",
    "dp110": "DP 110 Rohsignal",
    "receiver": "LAN-Empfangsart",
    "source": "Datenquelle",
    "mode": "Modus",
    "clean_count": "Reinigungen gesamt",
    "total_clean_area": "Gesamtfläche Rohwert",
    "total_clean_time": "Gesamtzeit Rohwert",
    "power_go": "Fegen Signal",
    "dust_collection": "Absaugung Signal",
    "received": "Letzter LAN-Empfang",
    "push": "Letzte Tuya-Meldung",
}
ICONS = {
    "operating": "robot-vacuum",
    "run_time": "timer-outline",
    "area": "floor-plan",
    "fan": "fan",
    "water": "water",
    "volume": "volume-high",
    "fault": "alert-circle-outline",
    "program": "format-list-bulleted",
    "pause_signal": "pause-circle-outline",
    "quiet_signal": "weather-night",
    "boost_signal": "fan-plus",
    "mop_signal": "water-outline",
    "y_signal": "routes",
    "receiver": "access-point",
    "source": "lan",
    "mode": "tune",
    "clean_count": "counter",
    "total_clean_area": "floor-plan",
    "total_clean_time": "clock-outline",
    "profil": "lan-connect",
    "coverage": "map-marker-path",
}
NAMES["depth_signal"] = "Tiefenreinigung Signal"
ICONS["depth_signal"] = "layers-outline"
NAMES["schedule_report"] = "Zeitplan · Letzte Meldung"
ICONS["schedule_report"] = "calendar-clock"
NAMES["maintenance"] = "Wartung (lokal)"
ICONS["maintenance"] = "tools"
NAMES["coverage"] = "Fahrspurabdeckung"
NAMES["last_run"] = "Letzte Reinigung"
ICONS["last_run"] = "calendar-check"
NAMES.update(
    minutes="Reinigungsdauer",
    hours="Gesamtdauer",
    area="Reinigungsfläche",
    total_clean_area="Gesamtfläche",
    problem="Fehlerstatus",
    mop_signal="Wischaufsatz montiert",
)
ICONS.update(
    minutes="timer-outline", hours="clock-outline", problem="alert-circle-outline"
)
UNITS = {
    "minutes": "min",
    "hours": "h",
    "area": "m²",
    "total_clean_area": "m²",
    "coverage": "%",
}


def problem(data):
    code = data.get("fault")
    if data.get("state_code") in ("error", "fault") and not code:
        return "Störung gemeldet"
    if code is None:
        return None
    if code == 0:
        return "Kein Fehler"
    if code == 32768:
        return "Staubbehälter prüfen (32768, vorläufig)"
    if code == 1048576:
        return "Stand und Bodenkontakt prüfen (1048576, vorläufig)"
    if code == 8192:
        return "Blockierung prüfen (8192)"
    if code == 33554432:
        return "Rückweg zur Station prüfen (33554432)"
    return f"Fehler {code}"


class Base(CoordinatorEntity):
    _attr_has_entity_name = True
    _attr_device_info = DeviceInfo(
        identifiers={(DOMAIN, "l6")},
        name="NOVA L6 Pro",
        manufacturer="Laresar",
        model="L6 Pro",
    )


class Sensor(Base, SensorEntity):
    _unrecorded_attributes = frozenset(
        {
            "letzter_lan_empfang",
            "letzte_tuya_meldung",
            "empfangen_utc",
            "reinigungszeiten",
            "ruhefenster",
        }
    )

    def __init__(self, c, key):
        super().__init__(c)
        self.key = key
        self._attr_unique_id = DOMAIN + "_" + key
        self._attr_name = NAMES[key]
        if key in ICONS:
            self._attr_icon = "mdi:" + ICONS[key]
        if key in UNITS:
            self._attr_native_unit_of_measurement = UNITS[key]
        if key in OPTIONAL or key in TIMESTAMPS:
            self._attr_entity_registry_enabled_default = False
        if key in OPTIONAL or key in (
            "source",
            "receiver",
            "received",
            "push",
            "coverage",
        ):
            from homeassistant.const import EntityCategory

            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key == "battery":
            self._attr_device_class = SensorDeviceClass.BATTERY
            self._attr_native_unit_of_measurement = "%"
        if key in ("received", "push", "last_run"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def icon(self):
        data = self.coordinator.data or {}
        if self.key == "operating":
            return {
                "remotectl": "mdi:remote",
                "curpointing": "mdi:target",
                "pointing": "mdi:target",
                "pause": "mdi:pause-circle",
                "tocharge": "mdi:home-import-outline",
                "chargring": "mdi:battery-charging",
                "fullcharge": "mdi:battery-check",
                "fault": "mdi:alert-circle",
                "error": "mdi:alert-circle",
                "selectroom": "mdi:floor-plan",
            }.get(data.get("state_code"), "mdi:robot-vacuum")
        if self.key == "problem":
            if problem(data) is None:
                return "mdi:help-circle-outline"
            return (
                "mdi:check-circle-outline"
                if problem(data) == "Kein Fehler"
                else "mdi:alert-circle"
            )
        return super().icon

    @property
    def native_value(self):
        if self.key == "schedule_report":
            return time_label(self.coordinator.stream.extras.reports.clock)
        if self.key == "maintenance":
            return maintenance(self.coordinator)[0]
        if self.key == "last_run":
            from datetime import datetime

            end = self.coordinator.history.last.get("ende")
            return datetime.fromisoformat(end) if end else None
        if self.key == "coverage":
            return self.coordinator.stream.trace.summary.get("abdeckung_prozent")
        data = self.coordinator.data
        if self.key == "problem":
            return problem(data)
        if self.key in ("minutes", "hours"):
            raw, scale = (
                ("run_time", 60)
                if self.key == "minutes"
                else ("total_clean_time", 3600)
            )
            return round(data[raw] / scale, 2) if data.get(raw) is not None else None
        value = data.get(self.key)
        if self.key == "profil" and value is not None:
            return len(value)
        return value

    @property
    def extra_state_attributes(self):
        if self.key == "schedule_report":
            reports = self.coordinator.stream.extras.reports
            details = time_details(reports.clock)
            for attr, key in (("last_windows", "ruhefenster"), ("last_plans", "reinigungszeiten")):
                last = time_details(getattr(reports, attr, None))
                if last:
                    details["zuletzt_" + key] = last[key]
                    details[key + "_utc"] = last["empfangen_utc"]
            return details
        if self.key == "maintenance":
            details = maintenance(self.coordinator)[1]
            for key, label in (
                ("filter", "filter"),
                ("main_brush", "hauptbuerste"),
                ("side_brush", "seitenbuerste"),
            ):
                row = details.get("lokale_teile", {}).get(key, {})
                if "hours_since_service" in row:
                    details[label + "_seit_wartung"] = (
                        str(row["hours_since_service"]).replace(".", ",") + " h"
                    )
            return details
        if self.key in ("receiver", "source"):
            from homeassistant.util import dt as dt_util

            attrs = {}
            if self.key == "source":
                attrs["lan_datenpunkte"] = self.coordinator.data.get("dp", [])
            for key, label in (
                ("received", "letzter_lan_empfang"),
                ("push", "letzte_tuya_meldung"),
            ):
                when = self.coordinator.data.get(key)
                if when is not None:
                    attrs[label] = dt_util.as_local(when).isoformat(timespec="seconds")
            return attrs
        if self.key == "last_run":
            last = self.coordinator.history.last
            return {**summary(last), **last}
        if self.key == "coverage":
            return dict(self.coordinator.stream.trace.summary)
        if self.key == "problem":
            return {"code": self.coordinator.data.get("fault")}
        if self.key in CANDIDATES:
            attrs = {"lan_dp": CANDIDATES[self.key][1], "zuordnung": "vorläufig"}
            if self.key in ("battery", "operating", "mop_signal"):
                attrs["quelle"] = "LAN"
                if self.key in ("battery", "mop_signal") or self.coordinator.data.get(
                    "state_code"
                ) in (
                    "fullcharge",
                    "selectroom",
                    "remotectl",
                    "curpointing",
                    "totaling",
                    "tocharge",
                    "chargring",
                    "pause",
                ):
                    attrs["zuordnung"] = "im Gerätetest beobachtet"
            if (
                self.key == "pause_signal"
                and self.coordinator.data.get(self.key) is not None
            ):
                attrs["zuordnung"] = "im Gerätetest beobachtet"
            if self.key == "y_signal":
                attrs.update(quelle="LAN", zuordnung="im Gerätetest beobachtet")
            if self.key == "operating":
                data = self.coordinator.data
                attrs = {
                    "fahrspur": caption(
                        self.coordinator.stream.trace.reference_state()
                    ),
                    "y_modus": data.get("y_signal"),
                    "tiefenreinigung": data.get("depth_signal"),
                    "teppichbooster": data.get("boost_signal"),
                    **attrs,
                }
                attrs["statuscode"] = data.get("state_code")
            return attrs
        if self.key == "profil":
            return self.coordinator.data.get("profil", {})
        return None


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data["lan"]:
        async_add_entities(Supply(entry.runtime_data, dp) for dp in (119, 120, 121))
    async_add_entities(
        Sensor(entry.runtime_data, k)
        for k in NAMES
        if entry.data["lan"]
        or k in ("source", "push", "clean_count", "total_clean_area", "hours", "mode")
    )


class Supply(Base, SensorEntity):
    _attr_native_unit_of_measurement = "%"
    _attr_icon = "mdi:brush"

    def __init__(self, c, dp):
        from .supplies import SUPPLIES

        super().__init__(c)
        self.dp = dp
        name, self.limit, _ = SUPPLIES[dp]
        self._attr_name = name + " · Restlaufzeit"
        self._attr_unique_id = DOMAIN + "_supply_" + str(dp)
        if dp == 121:
            self._attr_icon = "mdi:air-filter"

    @property
    def report(self):
        lan = self.coordinator.stream.extras.reports.counters.get(str(self.dp), {})
        push = self.coordinator.part_push.get(self.dp, {})
        return push if not lan or push.get("utc", "") > lan.get("utc", "") else lan

    @property
    def native_value(self):
        from .supplies import percent

        return percent(self.dp, self.report.get("raw"))

    @property
    def extra_state_attributes(self):
        return {
            "rohwert": self.report.get("raw"),
            "maximum": self.limit,
            "reststunden": round(self.report["raw"] / 3600, 2) if self.native_value is not None else None,
            "letzte_meldung_utc": self.report.get("utc"),
            "quelle": self.report.get("source", f"LAN DP {self.dp}") if self.report else None,
        }

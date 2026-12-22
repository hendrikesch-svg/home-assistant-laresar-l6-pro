"""Direct actions backed by the same checks as the vacuum entity."""

from datetime import datetime, timezone

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from .cleanup import DIALOG_ENTITIES
from .control import ACTIONS, PAUSED
from .model import DOMAIN
from .sensor import Base

BUTTONS = (
    ("start", "Start", "Reinigung starten / fortsetzen", "mdi:play"),
    ("pause", "Pause", "Reinigung pausieren", "mdi:pause"),
    ("home", "Station", "Zur Ladestation", "mdi:home-import-outline"),
)


class RobotButton(Base, ButtonEntity):
    def __init__(self, coordinator, key, action, name, icon):
        super().__init__(coordinator)
        self.action = action
        self._attr_entity_registry_enabled_default = (
            f"button_{key}" not in DIALOG_ENTITIES
        )
        self._attr_unique_id = f"{DOMAIN}_button_{key}"
        self._attr_name = name
        self._attr_icon = icon

    @property
    def available(self):
        c = self.coordinator
        state = c.data.get("state_code")
        action = (
            "Fortsetzen" if self.action == "Start" and state in PAUSED else self.action
        )
        return (
            super().available
            and c.control.ready
            and not c.control.busy
            and state in ACTIONS[action][2]
            and (self.action != "Start" or c.data.get("fault") == 0)
        )

    async def async_press(self):
        await self.coordinator.control.execute(self.action)


class PulseButton(RobotButton):
    @property
    def extra_state_attributes(self):
        if self.action != "Verbrauch abfragen":
            return super().extra_state_attributes
        return {"letzter_abruf": dict(getattr(self.coordinator.control, "supply_result", None) or {}) or None}

    def __init__(self, coordinator, key, action, name, icon):
        super().__init__(coordinator, key, action, name, icon)
        if action == "Wartung":
            self._attr_entity_category = EntityCategory.CONFIG
            self._attr_entity_registry_enabled_default = False

    @property
    def available(self):
        c = self.coordinator
        return not c.control.busy and c.control.pulse_ready(self.action)


PULSE_BUTTONS = (
    ("supplies", "Verbrauch abfragen", "Wartung · Restlaufzeiten abrufen", "mdi:tools"),
    ("get_map", "Karte", "LAN · Karte abrufen", "mdi:map"),
    ("get_path", "Fahrspur", "LAN · Fahrspur abrufen", "mdi:map-marker-path"),
    (
        "get_both",
        "Karte und Fahrspur",
        "LAN · Karte und Fahrspur abrufen",
        "mdi:map-sync",
    ),
    ("find", "Suchen", "Roboter suchen", "mdi:volume-high"),
    ("empty", "Absaugen", "Station · Staub absaugen", "mdi:vacuum"),
    ("maintenance", "Wartung", "Wartung abfragen (Test)", "mdi:tools"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data["lan"]:
        from .drive import MOVES

        async_add_entities(
            Direction(entry.runtime_data, k, v) for k, v in MOVES.items()
        )
        async_add_entities(
            [MaintenanceMarker(entry.runtime_data), ResetCounter(entry.runtime_data)]
        )
        async_add_entities(
            PulseButton(entry.runtime_data, *args) for args in PULSE_BUTTONS
        )
        async_add_entities(RobotButton(entry.runtime_data, *args) for args in BUTTONS)


class MaintenanceMarker(Base, ButtonEntity):
    _attr_name = "Wartung vermerken"
    _attr_icon = "mdi:tools"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_unique_id = DOMAIN + "_maintenance_marker"

    @property
    def available(self):
        c = self.coordinator
        return (
            super().available
            and c.data.get("source", "").startswith("LAN")
            and c.data.get("total_clean_time") is not None
        )

    async def async_press(self):
        if not self.available:
            raise HomeAssistantError("Gesamtdauer fehlt.")
        c = self.coordinator
        entry = c.config_entry
        baseline = {
            k: c.data[k]
            for k in ("total_clean_time", "total_clean_area", "clean_count")
            if c.data.get(k) is not None
        }
        baseline["utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, "service_baseline": baseline}
        )
        c.async_update_listeners()


class Direction(Base, ButtonEntity):
    def __init__(self, c, key, label):
        super().__init__(c)
        self.key = key
        self._attr_unique_id = DOMAIN + "_drive_" + key
        self._attr_name = "Fernsteuerung · " + label
        self._attr_icon = (
            "mdi:"
            + dict(
                forward="arrow-up",
                backward="arrow-down",
                left="arrow-left",
                right="arrow-right",
                stop="stop-circle",
            )[key]
        )

    @property
    def available(self):
        return self.coordinator.control.drive.available(self.key)

    async def async_press(self):
        await self.coordinator.control.drive.press(self.key)


class ResetCounter(Base, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Wartung · Teilezähler zurücksetzen"
    _attr_unique_id = DOMAIN + "_reset_confirm"
    _attr_icon = "mdi:restore-alert"

    @property
    def available(self):
        from .supplies import CLEAR

        ctl = self.coordinator.control
        return not ctl.busy and ctl.reset_choice() != CLEAR

    async def async_press(self):
        await self.coordinator.control.confirm_part()

"""Local settings. Control restoration requires explicit opt-in."""

from datetime import timedelta

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .model import DOMAIN
from .sensor import Base


class Listener(Base, SwitchEntity):
    _attr_name = "LAN-Dauerempfang"
    _attr_icon = "mdi:access-point"
    _attr_unique_id = DOMAIN + "_listener"
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self):
        return self.coordinator.listen

    async def change(self, value):
        entry = self.coordinator.config_entry
        self.hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                "listen": value,
                "restore_control": bool(value and entry.options.get("restore_control")),
            },
        )
        if not value:
            self.coordinator.control.clear_part()
            self.coordinator.control.enabled = False
            self.coordinator.control.drive.interrupt.set()
            self.coordinator.control.experimental = False
        self.coordinator.listen = value
        self.coordinator.update_interval = timedelta(seconds=2 if value else 30)
        await self.coordinator.async_refresh()
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs):
        await self.change(True)

    async def async_turn_off(self, **kwargs):
        await self.change(False)


class Archive(Listener):
    _attr_name = "Letzte Fahrspur speichern"
    _attr_icon = "mdi:image-multiple-outline"
    _attr_unique_id = DOMAIN + "_save_image"

    @property
    def is_on(self):
        return self.coordinator.history.save_image

    async def change(self, value):
        history = self.coordinator.history
        async with history.lock:
            entry = history.entry
            self.hass.config_entries.async_update_entry(
                entry, options={**entry.options, "save_image": value}
            )
            if not value:
                history.png = None
                await history.write()
        self.coordinator.async_update_listeners()


class Permission(Listener):
    _attr_name = "Lokale Steuerung"
    _attr_unique_id = DOMAIN + "_control"
    _attr_icon = "mdi:robot-vacuum"

    @property
    def is_on(self):
        return self.coordinator.control.enabled

    async def change(self, value):
        if value and not self.coordinator.listen:
            from homeassistant.exceptions import HomeAssistantError

            raise HomeAssistantError("Zuerst LAN-Dauerempfang einschalten.")
        if not value:
            self.coordinator.control.clear_part()
            entry = self.coordinator.config_entry
            self.hass.config_entries.async_update_entry(
                entry, options={**entry.options, "restore_control": False}
            )
        if not value:
            self.coordinator.control.drive.interrupt.set()
            self.coordinator.control.experimental = False
        self.coordinator.control.enabled = value
        self.coordinator.async_update_listeners()


class Restore(Listener):
    _attr_name = "Steuerungsfreigabe beibehalten"
    _attr_unique_id = DOMAIN + "_restore_control"
    _attr_icon = "mdi:restart"

    @property
    def is_on(self):
        return self.coordinator.config_entry.options.get("restore_control", False)

    async def change(self, value):
        if value and not self.coordinator.control.ready:
            from homeassistant.exceptions import HomeAssistantError

            raise HomeAssistantError(
                "Zuerst lokale Steuerung und Dauerempfang aktivieren."
            )
        entry = self.coordinator.config_entry
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, "restore_control": value}
        )
        self.async_write_ha_state()


class Experimental(Listener):
    _attr_entity_registry_enabled_default = False
    _attr_name = "Testfunktionen freigeben"
    _attr_unique_id = DOMAIN + "_experimental"
    _attr_icon = "mdi:flask-outline"

    @property
    def is_on(self):
        return self.coordinator.control.experimental

    async def change(self, value):
        if value and not self.coordinator.control.ready:
            from homeassistant.exceptions import HomeAssistantError

            raise HomeAssistantError(
                "Zuerst lokale Steuerung und Dauerempfang aktivieren."
            )
        self.coordinator.control.experimental = value
        self.coordinator.async_update_listeners()


class Setting(Listener):
    _attr_entity_category = None

    def __init__(self, c, key):
        from .settings import SETTINGS

        super().__init__(c)
        self.key = key
        _, self._attr_name, icon, _ = SETTINGS[key]
        if key in ("depth_signal", "boost_signal", "y_signal"):
            self._attr_name = f"Reinigung · {self._attr_name}"
        self._attr_icon = "mdi:" + icon
        self._attr_unique_id = DOMAIN + "_set_" + key

    @property
    def available(self):
        return super().available and self.coordinator.control.can_set(self.key)

    @property
    def is_on(self):
        return self.coordinator.data.get(self.key) == "Ein"

    async def change(self, value):
        await self.coordinator.control.configure(self.key, "Ein" if value else "Aus")


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data["lan"]:
        async_add_entities(
            [
                cls(entry.runtime_data)
                for cls in (Listener, Archive, Permission, Restore, Experimental)
            ]
            + [
                Setting(entry.runtime_data, k)
                for k in (
                    "boost_signal",
                    "y_signal",
                    "depth_signal",
                    "mop_only",
                    "custom_rooms",
                )
            ]
        )

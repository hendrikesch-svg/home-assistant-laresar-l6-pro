from homeassistant.components.select import SelectEntity

from .model import DOMAIN
from .sensor import Base
from homeassistant.const import EntityCategory
from .supplies import CLEAR, SUPPLIES
from .settings import SETTINGS, reported


class Setting(Base, SelectEntity):
    def __init__(self, c, key):
        super().__init__(c)
        self.key = key
        if key == "fan":
            self._attr_entity_registry_enabled_default = False
        _, self._attr_name, icon, self.values = SETTINGS[key]
        if key == "water":
            self._attr_name = "Reinigung · Wassermenge"
        self._attr_icon = "mdi:" + icon
        self._attr_options = list(self.values)
        self._attr_unique_id = DOMAIN + "_set_" + key

    @property
    def extra_state_attributes(self):
        if self.key == "empty_frequency":
            from .settings import EMPTY_LABELS
            return {"intervalle": dict(zip(self.values, EMPTY_LABELS))}
        return {}

    @property
    def available(self):
        return (
            super().available
            and self.coordinator.control.can_set(self.key)
            and self.key in self.coordinator.data
        )

    @property
    def current_option(self):
        actual = self.coordinator.data.get(self.key)
        return next((k for k, v in self.values.items() if reported(v) == actual), None)

    async def async_select_option(self, option):
        await self.coordinator.control.configure(self.key, option)


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.cloud_maps.config:
        async_add_entities([MapView(entry.runtime_data)])
    if not entry.data["lan"]:
        return
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    entities = [
        Setting(entry.runtime_data, key) for key in ("fan", "water", "empty_frequency")
    ]
    entities.append(ResetChoice(entry.runtime_data))
    # Preserve existing automations using the 0.40 volume selector.
    old = registry.async_get_entity_id("select", DOMAIN, DOMAIN + "_set_volume")
    if old and registry.async_get(old).config_entry_id == entry.entry_id:
        entities.append(Setting(entry.runtime_data, "volume"))
    async_add_entities(entities)


class MapView(Base, SelectEntity):
    _attr_name = "Karte · Ansicht"
    _attr_unique_id = DOMAIN + "_map_view"
    _attr_icon = "mdi:map-search-outline"

    @property
    def options(self):
        from .cloud_maps import LIVE

        return [LIVE, *self.coordinator.cloud_maps.listing]

    @property
    def current_option(self):
        return self.coordinator.cloud_maps.choice

    @property
    def extra_state_attributes(self):
        return {"status": self.coordinator.cloud_maps.status}

    async def async_select_option(self, option):
        await self.coordinator.cloud_maps.refresh(option)


class ResetChoice(Base, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Wartung · Ersetztes Teil wählen"
    _attr_unique_id = DOMAIN + "_reset_choice"
    _attr_icon = "mdi:tools"
    _attr_options = [CLEAR, *(v[0] for v in SUPPLIES.values())]

    @property
    def available(self):
        return (
            self.coordinator.control.pulse_ready("Reset Filter")
            and not self.coordinator.control.busy
        )

    @property
    def current_option(self):
        return self.coordinator.control.reset_choice()

    async def async_select_option(self, option):
        self.coordinator.control.choose_part(option)

"""L6 Pro speech volume. No writes on startup."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import HomeAssistantError

from .model import DOMAIN
from .sensor import Base


class Volume(Base, NumberEntity):
    _attr_unique_id = DOMAIN + "_speech_volume"
    _attr_name = "Ton · Sprachlautstärke"
    _attr_icon = "mdi:volume-high"
    _attr_native_min_value = 0
    _attr_native_max_value = 10
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    @property
    def available(self):
        return (
            super().available
            and self.coordinator.control.can_set("volume")
            and self.native_value is not None
        )

    @property
    def native_value(self):
        return self.coordinator.data.get("volume")

    async def async_set_native_value(self, value):
        if (
            type(value) not in (int, float)
            or not 0 <= value <= 10
            or int(value) != value
        ):
            raise HomeAssistantError("Nur ganze Stufen von 0 bis 10 sind zulässig.")
        await self.coordinator.control.configure("volume", str(int(value)))


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data["lan"]:
        async_add_entities([Volume(entry.runtime_data)])

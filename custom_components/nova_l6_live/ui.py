"""One local device-page module. No panel or dashboard."""
from pathlib import Path
import logging

URL = "/nova_l6_live/controls-1.0.1rc2.js"
REGISTERED = "nova_l6_live_ui_v101rc2"


async def async_register(hass):
    if hass.data.get(REGISTERED) or "frontend" not in hass.config.components:
        return
    from homeassistant.components import frontend
    from homeassistant.components.http import StaticPathConfig

    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(URL, str(Path(__file__).with_name("controls.js")), False)]
        )
        frontend.add_extra_js_url(hass, URL)
        hass.data[REGISTERED] = True
    except Exception:
        logging.getLogger(__name__).exception(
            "NOVA-Dialog nicht geladen. Die HA-Einzelentitäten bleiben verfügbar."
        )

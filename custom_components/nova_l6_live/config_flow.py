import voluptuous as vol
from homeassistant.config_entries import ConfigFlow

from .model import DOMAIN, find, host_for


class Flow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        dev = find(self.hass)
        if dev is None:
            return self.async_abort(reason="missing")
        host = host_for(dev)
        if user_input is not None:
            if user_input["lan"] and (
                not host or host != getattr(self, "_shown", None)
            ):
                return self.async_abort(reason="no_host")
            return self.async_create_entry(
                title="NOVA L6 Pro Live", data={"lan": user_input["lan"], "host": host}
            )
        self._shown = host
        return self.async_show_form(
            step_id="user",
            description_placeholders={"ip": host or "–"},
            data_schema=vol.Schema({vol.Required("lan", default=False): bool}),
        )

    async def async_step_reconfigure(self, user_input=None):
        """Separate opt-in. Never prefill credentials or send them through actions."""
        from homeassistant.helpers.selector import (
            TextSelector,
            TextSelectorConfig,
            TextSelectorType,
        )

        entry = self._get_reconfigure_entry()
        current = entry.data.get("cloud_maps", {})
        errors = {}
        if user_input is not None:
            data = dict(entry.data)
            if not user_input["enabled"]:
                data.pop("cloud_maps", None)
            else:
                dev = find(self.hass)
                if dev is None:
                    return self.async_abort(reason="missing")
                if not all(
                    4 <= len(user_input.get(k, "").strip()) <= 128
                    for k in ("client_id", "client_secret")
                ):
                    errors["base"] = "credentials"
                else:
                    data["cloud_maps"] = {
                        "region": user_input["region"],
                        "target": dev.id,
                        "client_id": user_input["client_id"].strip(),
                        "client_secret": user_input["client_secret"].strip(),
                    }
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reconfigure",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("enabled", default=bool(current)): bool,
                    vol.Required("region", default=current.get("region", "eu")): vol.In(
                        {"eu": "Central Europe", "we": "Western Europe"}
                    ),
                    vol.Optional("client_id"): str,
                    vol.Optional("client_secret"): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
        )

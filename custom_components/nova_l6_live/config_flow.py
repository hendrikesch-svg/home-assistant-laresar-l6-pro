"""User-owned LAN credentials and independent, optional cloud maps."""

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .model import DOMAIN, PRODUCT, configured
from .stream import Stream


def probe(robot):
    """Use exactly the poll path used at runtime. Never send a control command."""
    stream = Stream()
    try:
        stream.read(robot, robot.host, False)
        return True
    except Exception:
        # Never put credentials or unfiltered device replies in a flow error.
        return False
    finally:
        stream.stop()


class Flow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return await self._lan("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._lan("reauth_confirm", user_input, self._get_reauth_entry())

    async def async_step_reconfigure(self, user_input=None):
        if not configured(self._get_reconfigure_entry().data):
            return await self.async_step_lan()
        return self.async_show_menu(step_id="reconfigure", menu_options=["lan", "maps"])

    async def async_step_lan(self, user_input=None):
        return await self._lan("lan", user_input, self._get_reconfigure_entry())

    async def _lan(self, step, user_input, entry=None):
        current = entry.data if entry else {}
        target = current.get("device_id") or current.get("cloud_maps", {}).get("target", "")
        errors = {}
        if user_input is not None:
            data = dict(current)
            data.update(device_id=user_input["device_id"].strip(),
                        host=user_input["host"].strip(),
                        local_key=user_input["local_key"], lan=True)
            robot = configured(data)
            if not robot or not user_input["confirm_profile"]:
                errors["base"] = "invalid_lan"
            elif target and target != robot.id:
                errors["base"] = "different_device"
            elif logging.getLogger("tinytuya").isEnabledFor(logging.DEBUG) or any(
                name in self.hass.config.components
                for name in ("tuya_local", "localtuya", "nova_migration", "nova_l6")
            ):
                errors["base"] = "conflict"
            elif not await self._verify(entry, robot):
                errors["base"] = "cannot_connect"
            elif entry:
                return self.async_update_reload_and_abort(
                    entry, data=data, options={**entry.options, "restore_control": False}
                )
            else:
                return self.async_create_entry(title="NOVA L6 Pro Live", data=data)
        return self.async_show_form(
            step_id=step, errors=errors,
            description_placeholders={"product": PRODUCT},
            data_schema=vol.Schema({
                vol.Required("device_id", default=target): str,
                vol.Required("host", default=current.get("host") or ""): str,
                vol.Required("local_key"): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required("confirm_profile", default=False): bool,
            }),
        )

    async def _verify(self, entry, robot):
        if entry and entry.state.value == "loaded":
            c = entry.runtime_data
            if c.listen:
                if c.robot != robot:
                    return False
                # Do not open a second connection to the same vacuum.
                c.stream.poll = 0
                await c.async_refresh()
                return c.last_update_success and c.data.get("source") == "LAN"
        return await self.hass.async_add_executor_job(probe, robot)

    async def async_step_maps(self, user_input=None):
        entry = self._get_reconfigure_entry()
        current = entry.data.get("cloud_maps", {})
        errors = {}
        if user_input is not None:
            data = dict(entry.data)
            if not user_input["enabled"]:
                data.pop("cloud_maps", None)
            else:
                dev = configured(entry.data)
                if dev is None:
                    return self.async_abort(reason="setup_required")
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
            step_id="maps",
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

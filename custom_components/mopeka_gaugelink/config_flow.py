"""Confirm a discovered GaugeLink candidate."""

import probatio

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .protocol import DOMAIN, diagnostic_frame


class GaugeLinkFlow(ConfigFlow, domain=DOMAIN):
    """One entry per confirmed Bluetooth address."""

    VERSION = 1

    async def async_step_bluetooth(self, discovery_info) -> ConfigFlowResult:
        if diagnostic_frame(discovery_info.manufacturer_data, discovery_info.service_uuids) is None:
            return self.async_abort(reason="not_supported")
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"address": discovery_info.address}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=f"GaugeLink {self.unique_id[-5:]}", data={})
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"address": self.unique_id},
            data_schema=probatio.Schema({}),
        )

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        configured = self._async_current_ids()
        candidates = sorted({
            info.address for info in bluetooth.async_discovered_service_info(self.hass, False)
            if info.address not in configured
            and diagnostic_frame(info.manufacturer_data, info.service_uuids) is not None
        })
        if not candidates:
            return self.async_abort(reason="no_devices_found")
        if user_input is not None and user_input[CONF_ADDRESS] in candidates:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=f"GaugeLink {address[-5:]}", data={})
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema({probatio.Required(CONF_ADDRESS): probatio.In(candidates)}),
        )

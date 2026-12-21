"""Confirm a discovered GaugeLink candidate."""

from __future__ import annotations

from typing import Any, override

import probatio

from homeassistant.components import bluetooth
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback

from .protocol import (
    CALIBRATION_SOURCES,
    CONF_CALIBRATION_POINTS,
    CONF_CALIBRATION_SOURCE,
    DEFAULT_CALIBRATION_SOURCE,
    DOMAIN,
    diagnostic_frame,
    parse_calibration_points,
)


class GaugeLinkFlow(ConfigFlow, domain=DOMAIN):
    """One entry per confirmed Bluetooth address."""

    VERSION = 1

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> GaugeLinkOptionsFlow:
        """Return the per-device calibration options flow."""
        return GaugeLinkOptionsFlow()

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


class GaugeLinkOptionsFlow(OptionsFlowWithReload):
    """Configure raw-to-level calibration points for this GaugeLink."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Validate and save this device's calibration points."""
        if user_input is not None:
            try:
                parse_calibration_points(user_input[CONF_CALIBRATION_POINTS])
            except ValueError:
                return self.async_show_form(
                    step_id="init",
                    data_schema=self._options_schema(
                        user_input[CONF_CALIBRATION_POINTS],
                        user_input[CONF_CALIBRATION_SOURCE],
                    ),
                    errors={"base": "invalid_calibration"},
                )
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self._options_schema(
                self.config_entry.options.get(CONF_CALIBRATION_POINTS, ""),
                self.config_entry.options.get(
                    CONF_CALIBRATION_SOURCE, DEFAULT_CALIBRATION_SOURCE
                ),
            ),
        )

    def _options_schema(self, current: str, current_source: str) -> probatio.Schema:
        """Build a form with this entry's current calibration value."""
        schema = probatio.Schema(
            {
                probatio.Required(
                    CONF_CALIBRATION_SOURCE, default=DEFAULT_CALIBRATION_SOURCE
                ): probatio.In(CALIBRATION_SOURCES),
                probatio.Required(CONF_CALIBRATION_POINTS, default=""): str,
            }
        )
        return self.add_suggested_values_to_schema(
            schema,
            {
                CONF_CALIBRATION_POINTS: current,
                CONF_CALIBRATION_SOURCE: current_source,
            },
        )

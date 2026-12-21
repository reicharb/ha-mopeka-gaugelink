"""Manual phone-app reading input for paired GaugeLink samples."""

from homeassistant.components import bluetooth
from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .protocol import DOMAIN

PHONE_APP_LEVEL = NumberEntityDescription(
    key="phone_app_percent",
    translation_key="phone_app_percent",
    native_min_value=0,
    native_max_value=100,
    native_step=0.1,
    mode=NumberMode.BOX,
    native_unit_of_measurement="%",
    entity_category=EntityCategory.CONFIG,
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the number where users enter the current Co-Pilot app percentage."""
    assert entry.unique_id is not None
    async_add_entities([PhoneAppLevelNumber(entry.unique_id, entry.entry_id, hass)])


class PhoneAppLevelNumber(NumberEntity):
    """Enter the app value to pair with Home Assistant's latest BLE packet."""

    _attr_has_entity_name = True

    def __init__(
        self, address: str, entry_id: str, hass: HomeAssistant
    ) -> None:
        self.entity_description = PHONE_APP_LEVEL
        self._entry_id = entry_id
        self._runtime = hass.data[DOMAIN][entry_id]
        self._attr_native_value = None
        self._attr_unique_id = f"{address}_phone_app_percent"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, address)}
        )

    async def async_set_native_value(self, value: float) -> None:
        """Store a fresh manual phone reading for the capture button."""
        self._attr_native_value = round(value, 1)
        self._runtime["phone_app_percent"] = self._attr_native_value
        self._runtime["phone_app_entered_at"] = bluetooth.MONOTONIC_TIME()
        self.async_write_ha_state()

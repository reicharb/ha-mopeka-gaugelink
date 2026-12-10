"""Passive GaugeLink discovery and packet diagnostics."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Register the confirmed device. Bluetooth already maintains the packet cache."""
    assert entry.unique_id is not None
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_BLUETOOTH, entry.unique_id)},
        manufacturer="Mopeka",
        model="GaugeLink BLE (observed signature)",
        name=entry.title,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """No radio connections or listeners are owned by this integration."""
    return True

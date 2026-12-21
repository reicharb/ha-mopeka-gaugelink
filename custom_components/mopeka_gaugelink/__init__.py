"""Passive GaugeLink discovery and packet diagnostics."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .protocol import DOMAIN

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
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "phone_app_percent": None,
        "phone_app_entered_at": None,
    }
    await hass.config_entries.async_forward_entry_setups(
        entry, [Platform.SENSOR, Platform.NUMBER, Platform.BUTTON]
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload platforms and their advertisement listeners."""
    unloaded = await hass.config_entries.async_unload_platforms(
        entry, [Platform.SENSOR, Platform.NUMBER, Platform.BUTTON]
    )
    if unloaded:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unloaded

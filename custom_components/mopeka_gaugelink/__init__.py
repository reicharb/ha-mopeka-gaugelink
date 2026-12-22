"""Passive GaugeLink discovery and packet diagnostics."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .protocol import (
    CONF_CALIBRATION_POINTS,
    CONF_CALIBRATION_SOURCE,
    DEFAULT_CALIBRATION_SOURCE,
    DOMAIN,
    parse_calibration_points,
)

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
    try:
        calibration_points = parse_calibration_points(
            entry.options.get(CONF_CALIBRATION_POINTS, "")
        )
    except ValueError:
        calibration_points = ()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "phone_app_percent": None,
        "phone_app_entered_at": None,
        "calibration_source": entry.options.get(
            CONF_CALIBRATION_SOURCE, DEFAULT_CALIBRATION_SOURCE
        ),
        "calibration_points": calibration_points,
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

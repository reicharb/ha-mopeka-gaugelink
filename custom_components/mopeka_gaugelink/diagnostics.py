"""Report only the selected device's most recent cached advertisement."""

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .protocol import diagnostic_frame


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    """Return a masked sample, never the Bluetooth adapter's full device list."""
    assert entry.unique_id is not None
    info = bluetooth.async_last_service_info(hass, entry.unique_id, connectable=False)
    if info is None:
        return {"status": "no_cached_advertisement"}
    frame = diagnostic_frame(info.manufacturer_data, info.service_uuids)
    if frame is None:
        return {"status": "latest_packet_does_not_match"}
    return {
        "status": "cached_sample",
        "manufacturer_id": "0x0C7C",
        "manufacturer_data_masked": frame,
        "seconds_since_received": max(0, round(bluetooth.MONOTONIC_TIME() - info.time)),
    }

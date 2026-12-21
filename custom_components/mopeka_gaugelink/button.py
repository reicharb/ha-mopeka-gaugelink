"""Button for saving a synchronized phone-app/Bluetooth comparison sample."""

from datetime import timedelta

from homeassistant.components import bluetooth
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .protocol import (
    COMPANY,
    COMPARISON_MAX_APP_AGE_SECONDS,
    COMPARISON_MAX_PACKET_AGE_SECONDS,
    DOMAIN,
    diagnostic_frame,
    diagnostic_payload_bytes,
    comparison_signal,
)

CAPTURE_SAMPLE = ButtonEntityDescription(
    key="capture_comparison_sample",
    translation_key="capture_comparison_sample",
    entity_category=EntityCategory.DIAGNOSTIC,
    icon="mdi:camera",
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the paired-sample capture button."""
    assert entry.unique_id is not None
    async_add_entities(
        [
            CaptureComparisonButton(
                entry.entry_id,
                entry.unique_id,
                hass.data[DOMAIN][entry.entry_id],
            )
        ]
    )


class CaptureComparisonButton(ButtonEntity):
    """Pair a user-entered app value with a fresh matching advertisement."""

    _attr_has_entity_name = True

    def __init__(
        self,
        entry_id: str,
        address: str,
        runtime: dict,
    ) -> None:
        self._entry_id = entry_id
        self._address = address
        self._runtime = runtime
        self.entity_description = CAPTURE_SAMPLE
        self._attr_unique_id = f"{address}_capture_comparison_sample"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, address)}
        )

    async def async_press(self) -> None:
        """Save the entered phone reading with the latest fresh BLE payload."""
        captured_at = dt_util.utcnow()
        app_percent = self._runtime.get("phone_app_percent")
        app_entered_at = self._runtime.get("phone_app_entered_at")
        if app_percent is None or app_entered_at is None:
            self._publish(
                {
                    "status": "enter_phone_reading_first",
                    "captured_at": captured_at.isoformat(),
                }
            )
            return

        app_age = max(0, bluetooth.MONOTONIC_TIME() - app_entered_at)
        if app_age > COMPARISON_MAX_APP_AGE_SECONDS:
            self._publish(
                {
                    "status": "phone_reading_stale",
                    "captured_at": captured_at.isoformat(),
                    "phone_reading_age_seconds": round(app_age, 1),
                }
            )
            return

        info = bluetooth.async_last_service_info(
            self.hass, self._address, connectable=False
        )
        if info is None:
            self._publish(
                {
                    "status": "no_cached_advertisement",
                    "captured_at": captured_at.isoformat(),
                    "phone_app_percent": app_percent,
                }
            )
            return

        masked = diagnostic_frame(info.manufacturer_data, info.service_uuids)
        if masked is None:
            self._publish(
                {
                    "status": "latest_packet_does_not_match",
                    "captured_at": captured_at.isoformat(),
                    "phone_app_percent": app_percent,
                }
            )
            return

        packet_age = max(0, bluetooth.MONOTONIC_TIME() - info.time)
        if packet_age > COMPARISON_MAX_PACKET_AGE_SECONDS:
            self._publish(
                {
                    "status": "packet_stale",
                    "captured_at": captured_at.isoformat(),
                    "phone_app_percent": app_percent,
                    "packet_age_seconds": round(packet_age, 1),
                }
            )
            return

        payload = info.manufacturer_data[COMPANY]
        self._publish(
            {
                "status": "captured",
                "captured_at": captured_at.isoformat(),
                "phone_app_percent": app_percent,
                "phone_reading_age_seconds": round(app_age, 1),
                "packet_received_at": (
                    captured_at - timedelta(seconds=packet_age)
                ).isoformat(),
                "packet_age_seconds": round(packet_age, 1),
                "rssi": info.rssi,
                "manufacturer_data_masked": masked,
                "manufacturer_data_bytes": diagnostic_payload_bytes(payload),
            }
        )

    def _publish(self, sample: dict) -> None:
        """Send the sample to the history entity."""
        self._runtime["comparison_sample"] = sample
        async_dispatcher_send(
            self.hass, comparison_signal(self._entry_id), sample
        )

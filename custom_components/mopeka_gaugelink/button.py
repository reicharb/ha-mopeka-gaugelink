"""Button for saving a synchronized phone-app/Bluetooth comparison sample."""

import asyncio
from datetime import timedelta

from homeassistant.components import bluetooth
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .protocol import (
    COMPANY,
    DOMAIN,
    comparison_difference,
    comparison_signal,
    diagnostic_frame,
    diagnostic_payload_bytes,
    estimate_from_frame,
    payload_byte_09,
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
        """Wait briefly for a fresh advertisement and pair it with the app value."""
        requested_at = dt_util.utcnow()
        request_started = bluetooth.MONOTONIC_TIME()
        app_percent = self._runtime.get("phone_app_percent")
        app_entered_at = self._runtime.get("phone_app_entered_at")
        if app_percent is None or app_entered_at is None:
            self._publish(
                {
                    "status": "enter_phone_reading_first",
                    "requested_at": requested_at.isoformat(),
                }
            )
            return

        info = await self._async_wait_for_matching_advertisement()
        capture_wait = max(0, bluetooth.MONOTONIC_TIME() - request_started)
        if info is None:
            self._publish(
                {
                    "status": "advertisement_timeout",
                    "requested_at": requested_at.isoformat(),
                    "capture_wait_seconds": round(capture_wait, 1),
                    "phone_app_percent": app_percent,
                }
            )
            return

        captured_at = dt_util.utcnow()
        packet_age = max(0, bluetooth.MONOTONIC_TIME() - info.time)
        masked = diagnostic_frame(info.manufacturer_data, info.service_uuids)
        if masked is None:
            self._publish(
                {
                    "status": "latest_packet_does_not_match",
                    "requested_at": requested_at.isoformat(),
                    "captured_at": captured_at.isoformat(),
                    "phone_app_percent": app_percent,
                    "capture_wait_seconds": round(capture_wait, 1),
                }
            )
            return

        payload = info.manufacturer_data[COMPANY]
        _, guess_percent = estimate_from_frame(payload)
        self._publish(
            {
                "status": "captured",
                "requested_at": requested_at.isoformat(),
                "captured_at": captured_at.isoformat(),
                "phone_app_percent": app_percent,
                "ha_guess_percent": guess_percent,
                "difference_points": comparison_difference(app_percent, guess_percent),
                "payload_byte_09": payload_byte_09(payload),
                "phone_value_last_set_at": app_entered_at,
                "capture_wait_seconds": round(capture_wait, 1),
                "packet_received_at": (
                    captured_at - timedelta(seconds=packet_age)
                ).isoformat(),
                "packet_age_seconds": round(packet_age, 1),
                "rssi": info.rssi,
                "manufacturer_data_masked": masked,
                "manufacturer_data_bytes": diagnostic_payload_bytes(payload),
            }
        )

    async def _async_wait_for_matching_advertisement(self):
        """Wait for a new matching advertisement instead of using a cached frame."""
        result: asyncio.Future = self.hass.loop.create_future()

        @callback
        def _on_advertisement(info) -> None:
            if (
                info.address == self._address
                and not bluetooth.async_advertisement_restored(self.hass, info)
                and diagnostic_frame(info.manufacturer_data, info.service_uuids)
                is not None
                and not result.done()
            ):
                result.set_result(info)

        unsubscribe = bluetooth.async_register_advertisement_callback(
            self.hass, _on_advertisement, self._address
        )
        try:
            return await asyncio.wait_for(result, timeout=30)
        except TimeoutError:
            return None
        finally:
            unsubscribe()

    def _publish(self, sample: dict) -> None:
        """Send the sample to the history entity."""
        self._runtime["comparison_sample"] = sample
        async_dispatcher_send(
            self.hass, comparison_signal(self._entry_id), sample
        )

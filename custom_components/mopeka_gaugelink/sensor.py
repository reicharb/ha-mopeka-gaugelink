"""GaugeLink reception diagnostics and experimental tank level."""

from datetime import timedelta

from homeassistant.components import bluetooth
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .protocol import (
    COMPANY,
    CONF_CALIBRATION_POINTS,
    CONF_CALIBRATION_SOURCE,
    DEFAULT_CALIBRATION_SOURCE,
    diagnostic_frame,
    diagnostic_payload_bytes,
    calibration_reading,
    estimate_from_frame,
    estimated_temperature_c,
    interpolate_calibration,
    parse_calibration_points,
    payload_byte_09,
    comparison_signal,
)

SENSORS = (
    SensorEntityDescription(
        key="tank_level_estimate",
        translation_key="tank_level_estimate",
        native_unit_of_measurement="%",
        suggested_display_precision=1,
        icon="mdi:gauge",
    ),
    SensorEntityDescription(
        key="tank_level_calibrated",
        translation_key="tank_level_calibrated",
        native_unit_of_measurement="%",
        suggested_display_precision=1,
        icon="mdi:gauge",
    ),
    SensorEntityDescription(
        key="temperature_estimate",
        translation_key="temperature_estimate",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="raw_advertisement",
        translation_key="raw_advertisement",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:bluetooth",
    ),
    SensorEntityDescription(
        key="payload_byte_09",
        translation_key="payload_byte_09",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:counter",
    ),
    SensorEntityDescription(
        key="signal_strength",
        translation_key="signal_strength",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement="dBm",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="last_seen",
        translation_key="last_seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

COMPARISON_SAMPLE = SensorEntityDescription(
    key="comparison_sample",
    translation_key="comparison_sample",
    native_unit_of_measurement="%",
    suggested_display_precision=1,
    entity_category=EntityCategory.DIAGNOSTIC,
)

PHONE_VS_BLUETOOTH_DIFFERENCE = SensorEntityDescription(
    key="phone_vs_bluetooth_difference",
    translation_key="phone_vs_bluetooth_difference",
    native_unit_of_measurement="%",
    suggested_display_precision=1,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Attach diagnostic entities to the already confirmed device."""
    assert entry.unique_id is not None
    try:
        points = parse_calibration_points(
            entry.options.get(CONF_CALIBRATION_POINTS, "")
        )
    except ValueError:
        points = ()
    entities: list[SensorEntity] = [
        GaugeLinkSensor(
            entry.unique_id,
            desc,
            points,
            entry.options.get(CONF_CALIBRATION_SOURCE, DEFAULT_CALIBRATION_SOURCE),
        )
        for desc in SENSORS
    ]
    entities.append(
        PhoneAppComparisonSampleSensor(entry.unique_id, entry.entry_id)
    )
    entities.append(
        PhoneVsBluetoothDifferenceSensor(entry.unique_id, entry.entry_id)
    )
    async_add_entities(entities)


class GaugeLinkSensor(SensorEntity):
    """Show the last matching reception from any scanner for this device."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_native_value = None

    def __init__(
        self,
        address: str,
        description: SensorEntityDescription,
        calibration_points: tuple[tuple[int, float], ...] = (),
        calibration_source: str = DEFAULT_CALIBRATION_SOURCE,
    ) -> None:
        self.entity_description = description
        self._address = address
        self._calibration_points = calibration_points
        self._calibration_source = calibration_source
        self._last_frame_time = float("-inf")
        self._attr_unique_id = f"{address}_{description.key}"
        self._attr_device_info = DeviceInfo(connections={(CONNECTION_BLUETOOTH, address)})

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(bluetooth.async_register_advertisement_callback(
            self.hass, self._on_frame, self._address
        ))
        info = bluetooth.async_last_service_info(self.hass, self._address, connectable=False)
        if info is not None:
            self._on_frame(info)

    @callback
    def _on_frame(self, info: bluetooth.BluetoothServiceInfoBleak) -> None:
        if (
            info.address != self._address
            or info.time <= self._last_frame_time
            or bluetooth.async_advertisement_restored(self.hass, info)
        ):
            return
        masked = diagnostic_frame(info.manufacturer_data, info.service_uuids)
        if masked is None:
            return
        self._last_frame_time = info.time
        attributes_changed = False
        if self.entity_description.key in (
            "tank_level_estimate",
            "tank_level_calibrated",
        ):
            data = info.manufacturer_data[COMPANY]
            raw, value = estimate_from_frame(data)
            calibration_raw = calibration_reading(data, self._calibration_source)
            attributes = {
                "raw_reading": raw,
                "candidate_bytes_02_03": list(
                    info.manufacturer_data[COMPANY][2:4]
                ),
                "candidate_little_endian_value": raw,
                "calibration_source": self._calibration_source,
                "calibration_reading": calibration_raw,
                "masked_packet": masked,
                "manufacturer_data_bytes": diagnostic_payload_bytes(
                    info.manufacturer_data[COMPANY]
                ),
                "calibration_points": [
                    {"raw": point_raw, "percent": percent}
                    for point_raw, percent in self._calibration_points
                ],
            }
            attributes_changed = self.extra_state_attributes != attributes
            self._attr_extra_state_attributes = attributes
            if self.entity_description.key == "tank_level_calibrated":
                value = interpolate_calibration(
                    calibration_raw, self._calibration_points
                )
        elif self.entity_description.key == "temperature_estimate":
            value = estimated_temperature_c(info.manufacturer_data[COMPANY])
        elif self.entity_description.key == "raw_advertisement":
            value = masked
        elif self.entity_description.key == "payload_byte_09":
            value = payload_byte_09(info.manufacturer_data[COMPANY])
        elif self.entity_description.key == "signal_strength":
            value = info.rssi
        else:
            age = max(0, bluetooth.MONOTONIC_TIME() - info.time)
            value = (dt_util.utcnow() - timedelta(seconds=age)).replace(microsecond=0)
        if attributes_changed or value != self._attr_native_value:
            self._attr_native_value = value
            self.async_write_ha_state()


class PhoneAppComparisonSampleSensor(SensorEntity):
    """Persist the app percentage paired with a fresh masked advertisement."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, address: str, entry_id: str) -> None:
        self.entity_description = COMPARISON_SAMPLE
        self._entry_id = entry_id
        self._attr_unique_id = f"{address}_phone_app_comparison_sample"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, address)}
        )
        self._attr_native_value = None
        self._attr_extra_state_attributes = {"status": "awaiting_capture"}

    async def async_added_to_hass(self) -> None:
        """Listen for comparison captures from the button entity."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, comparison_signal(self._entry_id), self._handle_sample
            )
        )

    @callback
    def _handle_sample(self, sample: dict) -> None:
        """Publish the phone reading and the packet captured beside it."""
        self._attr_native_value = sample.get("phone_app_percent")
        self._attr_extra_state_attributes = sample
        self.async_write_ha_state()


class PhoneVsBluetoothDifferenceSensor(SensorEntity):
    """Show phone percent minus the uncalibrated HA guess for each capture."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_native_unit_of_measurement = "%"
    _attr_suggested_display_precision = 1

    def __init__(self, address: str, entry_id: str) -> None:
        self.entity_description = PHONE_VS_BLUETOOTH_DIFFERENCE
        self._entry_id = entry_id
        self._attr_unique_id = f"{address}_phone_vs_bluetooth_difference"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, address)}
        )
        self._attr_native_value = None
        self._attr_extra_state_attributes = {"status": "awaiting_capture"}

    async def async_added_to_hass(self) -> None:
        """Listen for comparison captures from the button entity."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, comparison_signal(self._entry_id), self._handle_sample
            )
        )

    @callback
    def _handle_sample(self, sample: dict) -> None:
        """Show the phone-minus-HA difference and the capture details."""
        self._attr_native_value = sample.get("difference_points")
        self._attr_extra_state_attributes = sample
        self.async_write_ha_state()

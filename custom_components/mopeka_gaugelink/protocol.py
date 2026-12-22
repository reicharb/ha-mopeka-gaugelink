"""Observed GaugeLink advertisement signature and experimental level estimate."""

from collections.abc import Collection, Mapping

DOMAIN = "mopeka_gaugelink"
COMPANY = 0x0C7C
SERVICE = "0000fee5-0000-1000-8000-00805f9b34fb"
CONF_CALIBRATION_POINTS = "calibration_points"
CONF_CALIBRATION_SOURCE = "calibration_source"
CALIBRATION_SOURCE_BYTES_02_03 = "bytes_02_03"
CALIBRATION_SOURCE_BYTE_09 = "byte_09"
DEFAULT_CALIBRATION_SOURCE = CALIBRATION_SOURCE_BYTES_02_03
COMPARISON_SAMPLE_SIGNAL_PREFIX = f"{DOMAIN}_comparison_sample"
CALIBRATION_SOURCES = {
    CALIBRATION_SOURCE_BYTES_02_03: "Candidate bytes 2–3 (unverified)",
    CALIBRATION_SOURCE_BYTE_09: "Payload byte 9 (unverified)",
}


def comparison_signal(entry_id: str) -> str:
    """Return the dispatcher signal for phone-app comparison captures."""
    return f"{COMPARISON_SAMPLE_SIGNAL_PREFIX}_{entry_id}"


def estimate_from_frame(data: bytes) -> tuple[int, int | None]:
    """Estimate from an already validated frame. One calibration pair: 45 -> 67%."""
    raw = int.from_bytes(data[2:4], "little")
    percent = raw + 22
    return raw, percent if 0 <= percent <= 100 else None


def calibration_reading(data: bytes, source: str) -> int:
    """Return a selected candidate input; neither source is protocol-verified."""
    if source == CALIBRATION_SOURCE_BYTE_09:
        return data[9]
    return int.from_bytes(data[2:4], "little")


def payload_byte_09(data: bytes) -> int:
    """Return payload offset 9 as an uninterpreted byte value."""
    if len(data) != 11:
        raise ValueError("Expected an 11-byte GaugeLink manufacturer payload")
    return data[9]


def estimated_temperature_c(data: bytes) -> int:
    """Test the Pro-family temperature mapping on a validated GaugeLink packet."""
    return (data[2] & 0x7F) - 40


def comparison_difference(phone_percent: float, ha_percent: float | None) -> float | None:
    """Return phone minus Home Assistant percent, or None when HA has no value."""
    if ha_percent is None:
        return None
    return round(phone_percent - ha_percent, 1)


def parse_calibration_points(value: str) -> tuple[tuple[int, float], ...]:
    """Parse comma-separated raw:percentage pairs for one physical gauge."""
    if not value.strip():
        return ()

    points: list[tuple[int, float]] = []
    try:
        for pair in value.split(","):
            raw_text, percent_text = pair.strip().split(":")
            raw = int(raw_text.strip())
            percent = float(percent_text.strip())
            if not 0 <= raw <= 0xFFFF or not 0 <= percent <= 100:
                raise ValueError
            points.append((raw, percent))
    except (TypeError, ValueError) as err:
        raise ValueError(
            "Use comma-separated raw:percent pairs, for example 44:66.5, 51:67.5"
        ) from err

    points.sort()
    if len(points) < 2 or len({raw for raw, _ in points}) != len(points):
        raise ValueError("Enter at least two points with different raw readings")
    return tuple(points)


def interpolate_calibration(
    raw: int, points: tuple[tuple[int, float], ...]
) -> float | None:
    """Interpolate within the calibrated range; never extrapolate."""
    if len(points) < 2 or raw < points[0][0] or raw > points[-1][0]:
        return None

    for (raw_low, percent_low), (raw_high, percent_high) in zip(points, points[1:]):
        if raw_low <= raw <= raw_high:
            fraction = (raw - raw_low) / (raw_high - raw_low)
            return round(percent_low + fraction * (percent_high - percent_low), 1)

    return None


def diagnostic_frame(
    manufacturer_data: Mapping[int, bytes], service_uuids: Collection[str]
) -> str | None:
    """Return a shareable frame, masking the observed address-suffix bytes."""
    data = manufacturer_data.get(COMPANY, b"")
    if len(data) != 11 or data[0] != 0x13 or SERVICE not in service_uuids:
        return None
    return " ".join(
        "XX" if 5 <= i <= 7 else f"{value:02X}" for i, value in enumerate(data)
    )


def diagnostic_payload_bytes(data: bytes) -> dict[str, int]:
    """Expose observed payload bytes while withholding the embedded address suffix."""
    if len(data) != 11:
        return {}
    return {
        f"payload_byte_{index:02d}": value
        for index, value in enumerate(data)
        if not 5 <= index <= 7
    }

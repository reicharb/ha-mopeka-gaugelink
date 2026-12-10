"""Observed GaugeLink advertisement signature and experimental level estimate."""

from collections.abc import Collection, Mapping

DOMAIN = "mopeka_gaugelink"
COMPANY = 0x0C7C
SERVICE = "0000fee5-0000-1000-8000-00805f9b34fb"


def estimate_from_frame(data: bytes) -> tuple[int, int | None]:
    """Estimate from an already validated frame. One calibration pair: 45 -> 67%."""
    raw = int.from_bytes(data[2:4], "little")
    percent = raw + 22
    return raw, percent if 0 <= percent <= 100 else None


def estimated_temperature_c(data: bytes) -> int:
    """Test the Pro-family temperature mapping on a validated GaugeLink packet."""
    return (data[2] & 0x7F) - 40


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

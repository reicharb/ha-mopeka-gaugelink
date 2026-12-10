"""Observed GaugeLink advertisement signature; no inferred measurements."""

from collections.abc import Collection, Mapping

DOMAIN = "mopeka_gaugelink"
COMPANY = 0x0C7C
SERVICE = "0000fee5-0000-1000-8000-00805f9b34fb"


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

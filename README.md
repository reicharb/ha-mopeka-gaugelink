# Mopeka GaugeLink BLE for Home Assistant — protocol preview

Discover a GaugeLink BLE candidate through Home Assistant's Bluetooth integration
and download a masked packet sample. The device has two diagnostic entities:
**Bluetooth signal strength** (dBm at the receiving scanner) and **Last seen**
(the time Home Assistant last received a matching advertisement). They keep the
last observation if the gauge goes quiet and may be unknown after startup until
a packet arrives. It also exposes **Tank level guess (unverified)**,
**Tank level (calibrated)**, and **Temperature guess (unverified)**.
**Advertisement payload (masked)** stores each distinct manufacturer payload
in Home Assistant history for later comparison.
**Payload byte 9 (unverified)** separately stores that byte's integer value in
history when it changes, making it easier to graph against the phone app.
The **Phone app level input**, **Capture comparison sample** button, and
**Phone/Bluetooth comparison sample** sensor let you save a time-paired sample.
Existing Pro Plus entities are independent. No pairing or proxy firmware change
is required.

## Compare the guesses with the app

The level guess reads manufacturer bytes 2–3 (zero-based, unsigned little-endian)
and adds 22. The temperature guess applies `(byte[2] & 0x7F) - 40` °C, borrowed
from a different Mopeka sensor family. Neither formula is validated for GaugeLink;
the level guess has disagreed with the phone app.

On the GaugeLink device page, open the level guess and expand **Attributes**.
`manufacturer_data_bytes` lists each observed manufacturer payload byte by
zero-based offset, except offsets 5–7, which are masked because they contain the
device-address suffix. `masked_packet` shows the same payload in hex.
`candidate_bytes_02_03` and `candidate_little_endian_value` make the current
level-guess input explicit; the bytes are not confirmed to represent level.
`raw_reading`, both guesses, and the calibrated-candidate sensor are
interpretations, not decoded protocol fields. Compare the byte attributes and
**Last seen** with the phone app's percentage and update time.

The **Advertisement payload (masked)** sensor stores the latest payload as its
state. History records a new row when the masked payload changes; identical
repeated advertisements are deduplicated. Bytes 5–7 are hidden because they
contain the device-address suffix. This is the parsed manufacturer payload,
not the complete over-the-air frame or any GATT data. **Last seen** continues
to record reception times independently.
The byte-9 sensor records only changes in that byte (repeated identical values
are deduplicated); it has no unit and does not convert the value to a percentage.

## Capture a phone-app comparison

When the Co-Pilot app shows the reading you want to compare, enter that value in
**Phone app level input** and press **Capture comparison sample**. The button
saves the app percentage with the next matching BLE advertisement, RSSI, packet
age, and capture time in the sample sensor's attributes/history. It waits up to
30 seconds for a new packet instead of pairing against a potentially stale
cached advertisement. The button press confirms the displayed phone value is
the one you intend to pair; the sample records when that number input was last
set. If `status` says `advertisement_timeout`, try again while the proxy is
hearing the GaugeLink.

The **Phone vs Bluetooth difference** sensor shows phone percent minus the
calibrated candidate at capture when configured; otherwise it falls back to the
unverified bytes-2–3 guess. Its `difference_basis` attribute says which value
was used. The attributes include both candidates, byte 9, the packet, and the
capture time. A zero difference at a manually entered calibration point confirms
the interpolation, not the underlying protocol.

This is a manual label plus a passive advertisement capture. It does not record
the phone's GATT exchange or prove which packet field the app uses.

## Calibrate tank level per GaugeLink

Open the integration entry's **Configure** options, choose **Payload byte 9
(unverified)**, and enter comma-separated `byte-value:percent` pairs for that
same GaugeLink:

```text
151:66.1, 152:66.3, 156:67.4, 158:67.5
```

The `152:66.3` point is the midpoint of two near-matched app readings (66.2%
and 66.4%) with the same byte-9 value. Treat this as a provisional House Tank
curve, not protocol truth.

The calibrated sensor linearly interpolates between the supplied points and
displays `unknown` below the lowest or above the highest calibrated byte-9 value.
It does not extrapolate or clamp. These House Tank points cover only the observed
66.1–67.5% range; they are not a decoded protocol or a universal mapping. Each
GaugeLink needs its own calibration. The existing bytes-2–3 candidate remains
available as an option and as a separate unverified guess.

The phone-app readings and packet captures collected so far do not establish
which payload bytes encode tank level, battery, or temperature. In particular,
the same app level has appeared with different values in bytes 2–3. The
advertisement signature is based on observed devices, not a published protocol
specification. Near-matched samples have shown app readings of 67.4%, 66.4%,
and 66.2% alongside candidate values 44, 42, and 48 respectively; this is not
enough evidence to assign semantics to those bytes.

## Install (Home Assistant 2026.12+)

Once this repository is published, open HACS → menu → **Custom repositories**,
add `https://github.com/reicharb/ha-mopeka-gaugelink` as an **Integration**, and
download **Mopeka GaugeLink BLE (Preview)**. Alternatively, copy the
`custom_components/mopeka_gaugelink` folder to the same location under your
Home Assistant configuration directory. Restart Home Assistant after installation.
In **Settings → Devices & services**, confirm the discovery or choose **Add
integration → Mopeka GaugeLink BLE (Preview)**. Check the address against your
device if multiple candidates appear. A local adapter or ESPHome Bluetooth proxy
must be in range.

## Collect a useful sample

1. Note the percentage and last update time shown by the **GaugeLink phone app**.
2. From the GaugeLink integration entry's menu, select **Download diagnostics**.
3. Share only `manufacturer_data_masked`, `seconds_since_received`, and the app
   reading with its time. A cached sample may predate the phone reading. If no
   matching packet is cached, try again after the device advertises.

Do not post the Bluetooth integration's full diagnostics. The masked sample hides
bytes 5–7, which matched the device address suffix on the observed unit. The
signature (company `0x0C7C`, service `FEE5`, 11 manufacturer bytes starting with
`0x13`) is based on one installation, not a published protocol specification.
Samples at different app readings or from another GaugeLink can help validate the
encoding. The ultrasonic Pro Plus uses a different format; its reading is a tank
reference, not a label for a GaugeLink packet.

## Test the packet parser

From the repository root: `python3 -m unittest discover -s tests -v`.

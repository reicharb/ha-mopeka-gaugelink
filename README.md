# Mopeka GaugeLink BLE for Home Assistant — protocol preview

Discover a GaugeLink BLE candidate through Home Assistant's Bluetooth integration
and download a masked packet sample. The device has two diagnostic entities:
**Bluetooth signal strength** (dBm at the receiving scanner) and **Last seen**
(the time Home Assistant last received a matching advertisement). They keep the
last observation if the gauge goes quiet and may be unknown after startup until
a packet arrives. This preview does not interpret battery, temperature, or fill percentage.
Existing Pro Plus entities are independent. No pairing or proxy firmware change
is required.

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

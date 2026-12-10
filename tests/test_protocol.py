"""Run with python3 -m unittest discover -s tests, without Home Assistant."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/mopeka_gaugelink"))
from protocol import COMPANY, SERVICE, diagnostic_frame, estimate_from_frame


class GaugeLinkFrames(unittest.TestCase):
    def test_phone_comparison_and_nearby_reading(self):
        frame = bytes.fromhex("13 BF 2D 00 53 AA BB CC FD 97 03")
        self.assertEqual(estimate_from_frame(frame), (45, 67))
        self.assertEqual(estimate_from_frame(frame[:2] + b"\x2e" + frame[3:]), (46, 68))

    def test_upper_limit_and_raw_retention(self):
        for raw, expected in [(78, 100), (79, None), (256, None)]:
            frame = bytes([0x13, 0xBF]) + raw.to_bytes(2, "little") + bytes(7)
            self.assertEqual(estimate_from_frame(frame), (raw, expected))

    def test_observed_variants_mask_embedded_identifier(self):
        for middle, tail in [("53", "FD 97 03"), ("52", "3D 98 03"), ("53", "1D 98 03")]:
            frame = bytes.fromhex(f"13 BF 2D 00 {middle} AA BB CC {tail}")
            self.assertEqual(
                diagnostic_frame({COMPANY: frame}, [SERVICE]),
                f"13 BF 2D 00 {middle} XX XX XX {tail}",
            )

    def test_pro_plus_does_not_match(self):
        self.assertIsNone(diagnostic_frame({0x0059: bytes.fromhex("08") + bytes(9)}, [SERVICE]))

    def test_reject_incomplete_or_unrecognized_frames(self):
        valid = bytes([0x13]) + bytes(10)
        for frame in [b"", valid[:-1], valid + b"\x00", bytes(11)]:
            self.assertIsNone(diagnostic_frame({COMPANY: frame}, [SERVICE]))
        self.assertIsNone(diagnostic_frame({COMPANY: valid}, []))

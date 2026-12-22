"""Run with python3 -m unittest discover -s tests, without Home Assistant."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/mopeka_gaugelink"))
from protocol import (
    COMPANY,
    SERVICE,
    CALIBRATION_SOURCE_BYTE_09,
    CALIBRATION_SOURCE_BYTES_02_03,
    calibration_reading,
    diagnostic_frame,
    estimate_from_frame,
    estimated_temperature_c,
    interpolate_calibration,
    parse_calibration_points,
    diagnostic_payload_bytes,
    payload_byte_09,
    comparison_difference,
    paired_level_comparison,
)


class GaugeLinkFrames(unittest.TestCase):
    def test_comparison_difference_uses_phone_minus_ha_guess(self):
        self.assertEqual(comparison_difference(66.3, 64.0), 2.3)
        self.assertEqual(comparison_difference(66.3, 66.3), 0.0)
        self.assertIsNone(comparison_difference(66.3, None))

    def test_paired_comparison_uses_byte9_calibration_when_available(self):
        frame = bytes.fromhex("13 BE 29 00 52 36 5B 10 7D 96 03")
        points = parse_calibration_points("150:66.3, 152:66.4, 156:67.4")
        sample = paired_level_comparison(66.3, frame, "byte_09", points)
        self.assertEqual(sample["ha_guess_percent"], 63)
        self.assertEqual(sample["calibrated_candidate_percent"], 66.3)
        self.assertEqual(sample["difference_points"], 0.0)
        self.assertEqual(sample["difference_basis"], "calibrated_byte_09")

    def test_paired_comparison_labels_unconfigured_guess_fallback(self):
        frame = bytes.fromhex("13 BE 29 00 52 36 5B 10 7D 96 03")
        sample = paired_level_comparison(66.3, frame, "byte_09", ())
        self.assertIsNone(sample["calibrated_candidate_percent"])
        self.assertEqual(sample["difference_points"], 3.3)
        self.assertEqual(
            sample["difference_basis"], "unverified_bytes_02_03_guess"
        )

    def test_payload_byte_09_is_exposed_without_interpretation(self):
        frame = bytes.fromhex("13 BE 31 00 66 36 5B 10 1D 97 03")
        self.assertEqual(payload_byte_09(frame), 0x97)
        with self.assertRaises(ValueError):
            payload_byte_09(frame[:-1])

    def test_house_tank_byte9_calibration_examples(self):
        points = parse_calibration_points("151:66.1, 152:66.3, 156:67.4, 158:67.5")
        for byte_09, expected in ((151, 66.1), (152, 66.3), (156, 67.4), (158, 67.5)):
            frame = bytes.fromhex("13 BE 31 00 66 36 5B 10 FD") + bytes(
                [byte_09, 0x03]
            )
            reading = calibration_reading(frame, CALIBRATION_SOURCE_BYTE_09)
            self.assertEqual(reading, byte_09)
            self.assertEqual(interpolate_calibration(reading, points), expected)
        self.assertIsNone(interpolate_calibration(150, points))
        self.assertIsNone(interpolate_calibration(159, points))

    def test_selectable_calibration_readings(self):
        frame = bytes.fromhex("13 BE 31 00 66 36 5B 10 FD 97 03")
        self.assertEqual(
            calibration_reading(frame, CALIBRATION_SOURCE_BYTES_02_03), 49
        )
        self.assertEqual(calibration_reading(frame, CALIBRATION_SOURCE_BYTE_09), 151)

    def test_diagnostic_bytes_expose_payload_but_mask_address(self):
        frame = bytes.fromhex("13 BE 30 00 66 36 5B 10 1D 98 03")
        self.assertEqual(
            diagnostic_payload_bytes(frame),
            {
                "payload_byte_00": 0x13,
                "payload_byte_01": 0xBE,
                "payload_byte_02": 0x30,
                "payload_byte_03": 0x00,
                "payload_byte_04": 0x66,
                "payload_byte_08": 0x1D,
                "payload_byte_09": 0x98,
                "payload_byte_10": 0x03,
            },
        )
        self.assertEqual(diagnostic_payload_bytes(frame[:-1]), {})

    def test_calibration_interpolates_and_rounds(self):
        points = parse_calibration_points("51:67.5, 44:66.5, 60:70")
        self.assertEqual(points, ((44, 66.5), (51, 67.5), (60, 70.0)))
        self.assertEqual(interpolate_calibration(44, points), 66.5)
        self.assertEqual(interpolate_calibration(47, points), 66.9)
        self.assertEqual(interpolate_calibration(51, points), 67.5)
        self.assertEqual(interpolate_calibration(56, points), 68.9)

    def test_calibration_does_not_extrapolate(self):
        points = ((44, 66.5), (51, 67.5))
        self.assertIsNone(interpolate_calibration(43, points))
        self.assertIsNone(interpolate_calibration(52, points))
        self.assertIsNone(interpolate_calibration(44, ()))
        self.assertIsNone(interpolate_calibration(44, ((44, 66.5),)))

    def test_calibration_validation(self):
        self.assertEqual(parse_calibration_points(""), ())
        for invalid in (
            "44:66.5",
            "44:66.5,44:70",
            "-1:20,10:30",
            "1:-1,2:20",
            "1:20,2:101",
            "one:20,two:30",
            "1:20;2:30",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_calibration_points(invalid)

    def test_temperature_uses_low_seven_bits_of_byte_two_only(self):
        for field, neighbor, expected in [(44, 0, 4), (0xAC, 1, 4), (38, 0, -2)]:
            frame = bytes([0x13, 0xBF, field, neighbor]) + bytes(7)
            self.assertEqual(estimated_temperature_c(frame), expected)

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
            expected = f"13 BF 2D 00 {middle} XX XX XX {tail}"
            self.assertEqual(diagnostic_frame({COMPANY: frame}, [SERVICE]), expected)

    def test_pro_plus_does_not_match(self):
        self.assertIsNone(diagnostic_frame({0x0059: bytes.fromhex("08") + bytes(9)}, [SERVICE]))

    def test_reject_incomplete_or_unrecognized_frames(self):
        valid = bytes([0x13]) + bytes(10)
        for frame in [b"", valid[:-1], valid + b"\x00", bytes(11)]:
            self.assertIsNone(diagnostic_frame({COMPANY: frame}, [SERVICE]))
        self.assertIsNone(diagnostic_frame({COMPANY: valid}, []))

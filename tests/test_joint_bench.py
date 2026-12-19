"""Exercise the dry J2 measurement sheet with synthetic readings only."""
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import joint_bench as bench


def readings():
    record = bench.template(2)
    record["setup"].update(dict.fromkeys(bench.SETUP_TEXT, "synthetic-test"))
    record["setup"].update(evidence="synthetic", recorded_at="2026-01-02T03:04:05Z",
                           angle_resolution_deg=0.001, force_resolution_n=0.01,
                           tip_resolution_mm=0.001, lever_mm=150, target_deg=20)
    for row in record["trials"]:
        sign = 1 if row["approach"] == "increasing" else -1
        error = sign * 0.1 + (row["cycle"] - 1) * 0.02
        row.update(start_deg=20 - sign, free_deg=20 + error, free_tip_mm=2 * error,
                   low_n=1, low_deg=20.15, low_tip_mm=0.3,
                   high_n=3, high_deg=20.25, high_tip_mm=0.55,
                   returned_deg=20.05, returned_tip_mm=0.1)
    return record


class ShoulderBenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.series = readings()

    def test_registered_shoulder_and_empty_measurements(self):
        document = bench.template(3)
        p = document["plan"]
        self.assertEqual((p["joint"], p["actuator"], p["part"]), ("J2_Shoulder", "A2", "RMD-X6-P20-60-E"))
        self.assertEqual(p["output_face_origin_mm"], [0, -52, 150])
        self.assertEqual(p["joint_origin_mm"], [0, 52, 150])
        self.assertEqual(p["nominal_elbow_radius_mm"], 200)
        for section, count in (("housing", 10), ("output", 12)):
            self.assertEqual(len(p["sections"][section]["hole_centres_mm"]), count)
        self.assertEqual(len(document["trials"]), 6)
        self.assertTrue(all(x is None for x in document["setup"].values()))
        self.assertTrue(all(row[k] is None for row in document["trials"] for k in bench.MEASUREMENTS))
        with self.assertRaises(ValueError):
            bench.analyze(json.dumps(document).encode())
        with self.assertRaises(ValueError):
            bench.template(1)

    def test_signed_play_external_repeatability_and_force_differences(self):
        data = copy.deepcopy(self.series)
        data["trials"].reverse()
        raw = json.dumps(data, indent=3).encode()
        result = bench.analyze(raw)
        self.assertEqual(result["raw_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertFalse(result["physical_execution_verified"])
        self.assertFalse(result["manufacturing_released"])
        self.assertIsNone(result["acceptance_limits"])
        self.assertEqual(result["setup"]["evidence"], "synthetic")
        values = result["unloaded_external_measurements"]
        self.assertAlmostEqual(values["deg"]["signed_mean_reversal"], .2)
        self.assertAlmostEqual(values["mm"]["mean_absolute_reversal"], .4)
        self.assertAlmostEqual(values["deg"]["repeatability_sample_sd"]["increasing"], .02 / math.sqrt(2))
        first = result["trials"][0]
        self.assertAlmostEqual(first["position_error_deg"], -.08)
        self.assertAlmostEqual(first["return_shift_deg"], .13)
        self.assertAlmostEqual(first["torque_increment_nm"], .3)
        self.assertAlmostEqual(first["angular_stiffness_nm_per_rad"], .3 / math.radians(.1))
        self.assertAlmostEqual(first["tip_stiffness_n_per_mm"], 8)

    def test_operator_declaration_is_not_hardware_verification(self):
        data = copy.deepcopy(self.series)
        data["setup"]["evidence"] = "operator_recorded"
        result = bench.analyze(json.dumps(data).encode())
        self.assertEqual(result["setup"]["evidence"], "operator_recorded")
        self.assertFalse(result["physical_execution_verified"])
        self.assertFalse(result["manufacturing_released"])

    def test_source_data_and_instrument_checks(self):
        for mutation in (
            lambda d: d["plan"].update(revision_sha256="a" * 64),
            lambda d: d["plan"]["sections"]["output"].update(bolt_circle_mm=12),
            lambda d: d["setup"].update(angle_instrument_and_calibration=" "),
            lambda d: d["setup"].update(lever_mm=True),
            lambda d: d["setup"].update(target_deg=100),
            lambda d: d["setup"].update(evidence="hardware_verified"),
            lambda d: d["setup"].update(recorded_at="2026-01-02"),
            lambda d: d["trials"].pop(),
            lambda d: d["trials"][0].update(approach="decreasing"),
            lambda d: d["trials"][0].update(start_deg=22),
            lambda d: d["trials"][0].update(high_n=1),
            lambda d: d["trials"][0].update(low_n=0),
            lambda d: d["trials"][0].update(high_deg=20.1501),
            lambda d: d["trials"][0].update(high_tip_mm=-1),
            lambda d: d["trials"][0].update(returned_deg=math.nan),
            lambda d: d["trials"][0].update(free_tip_mm=math.inf),
            lambda d: d["trials"][0].pop("low_n"),
        ):
            data = copy.deepcopy(self.series)
            mutation(data)
            with self.subTest(line=mutation.__code__.co_firstlineno), self.assertRaises(ValueError):
                bench.analyze(json.dumps(data).encode())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            bench.analyze(b'{"cycles":3,"cycles":4}')

    def test_cli_writes_an_svg_and_preserves_input_and_reports(self):
        exports = ROOT / "exports"
        exports.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=exports) as tmp, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            path = Path(tmp) / "sheet.json"
            dest = Path(tmp) / "report.json"
            cmd = ["template", str(path), "--cycles", "2"]
            bench.main(cmd)
            picture = ElementTree.parse(path.with_suffix(".svg"))
            self.assertIn("A2_housing_plate", "".join(picture.getroot().itertext()))
            self.assertEqual(json.loads(path.read_bytes())["plan"], self.series["plan"])
            raw = json.dumps(self.series).encode()
            path.write_bytes(raw)
            evaluate = ["analyze", str(path), "--out", str(dest)]
            bench.main(evaluate)
            self.assertEqual(json.loads(dest.read_bytes()), bench.analyze(raw))
            for duplicate in (cmd, evaluate):
                with self.assertRaises(SystemExit) as exc:
                    bench.main(duplicate)
                self.assertNotEqual(exc.exception.code, 0)
            self.assertEqual(path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()

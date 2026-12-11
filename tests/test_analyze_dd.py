import json
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import unittest

from src.analyze_dd import Recovery, compare_pair, count_hits, raw_difference, verify_csv, wilson


def pilot_payload(enabled):
    layout = [7, 3, 14, 12]
    return {
        "job_id": f"job-{enabled}", "dynamical_decoupling": enabled,
        "backend": "garnet", "calibration_set_id": "same-set", "use_metrics": True,
        "optimization_level": 2, "transpiler_seed": 3, "plaintext": 6,
        "ciphertext": 7, "matching_keys": [11], "shots_per_circuit": 100,
        "experiment_counts": [
            {"layout": "parallel_scratch", "iteration": rounds,
             "implementation": "parallel_scratch", "physical_key_qubits": layout.copy(),
             "circuit_depth": depth, "r_gates": r, "cz_gates": cz,
             "counts": {"1011": hits, "1010": 100 - hits}}
            for rounds, hits, depth, r, cz in [(0, 6, 2, 4, 0), (2, 60 if enabled else 55, 52, 78, 46)]
        ],
        "readout_calibration_counts": {"7,3,14,12": {
            "zero": {"0000": 100}, "one": {"1111": 90, "1110": 10}
        }},
    }


class RecoveryTests(unittest.TestCase):
    def test_raw_count_uses_all_shots_and_qiskit_bit_order(self):
        self.assertEqual(count_hits({"10 11": 17, "1101": 2, "0000": 81}, [11]), (17, 100))
        self.assertEqual(count_hits({"1011": 17, "1101": 2, "0000": 81}, [11, 13]), (19, 100))

    def test_invalid_or_empty_counts(self):
        for counts in ({}, {"1011": 0}, {"xyz": 1}, {"1011": -1}):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                count_hits(counts, [11])

    def test_difference_and_interval_use_raw_counts(self):
        delta, low, high = raw_difference(Recovery(557, 1024, 0.90), Recovery(603, 1024, 0.10))
        self.assertAlmostEqual(delta, 4.4921875)
        self.assertAlmostEqual(low, 0.200, places=2)
        self.assertAlmostEqual(high, 8.762, places=2)

    def test_interval_at_zero_is_nonzero_width(self):
        low, high = wilson(0, 100)
        self.assertEqual(low, 0)
        self.assertGreater(high, 0)
        _, diff_low, diff_high = raw_difference(Recovery(0, 100, 0), Recovery(0, 100, 0))
        self.assertAlmostEqual(-diff_low, diff_high)


    def test_repeat_and_zero_round_intervals(self):
        cases = [(516, 570, (5.27, 0.95, 9.57)),
                 (63, 54, (-0.88, -2.92, 1.15)),
                 (58, 70, (1.17, -0.94, 3.30))]
        for off, on, expected in cases:
            with self.subTest(off=off, on=on):
                result = raw_difference(Recovery(off, 1024, 0), Recovery(on, 1024, 0))
                self.assertEqual(tuple(round(item, 2) for item in result), expected)

    def test_reversing_conditions_flips_interval_with_unequal_sample_sizes(self):
        off, on = Recovery(10, 50, 0), Recovery(21, 70, 0)
        delta, low, high = raw_difference(off, on)
        self.assertAlmostEqual(delta, 10)
        self.assertEqual(raw_difference(on, off), (-delta, -high, -low))


class PairTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.off_path, self.on_path = (Path(temp.name) / f"{name}.json" for name in ("off", "on"))
        self.off, self.on = pilot_payload(False), pilot_payload(True)

    def compare(self):
        self.off_path.write_text(json.dumps(self.off), encoding="utf-8")
        self.on_path.write_text(json.dumps(self.on), encoding="utf-8")
        return compare_pair(self.off_path, self.on_path)

    def test_verifies_csv_and_detects_conflicting_rate(self):
        rows = self.compare()
        path = self.off_path.with_suffix(".csv")
        fields = ("iteration", "layout", "implementation", "physical_key_qubits", "backend",
                  "calibration_set_id", "use_metrics", "optimization_level", "transpiler_seed",
                  "matching_keys", "circuit_depth", "r_gates", "cz_gates")
        records = [dict({field: row[field] for field in fields}, job_id="job-False",
                        dynamical_decoupling=False, shots=100, plaintext="0x6", ciphertext="0x7",
                        raw_success=raw, mitigated_success=raw / 0.9)
                   for row, raw in zip(rows, (0.06, 0.55))]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=records[0])
            writer.writeheader()
            writer.writerows(records)
        verify_csv(path, rows, "off")
        path.write_text(path.read_text().replace(",0.55,", ",0.65,"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "CSV raw_success disagrees"):
            verify_csv(path, rows, "off")

    def test_separates_control_and_calibration_adjustment(self):
        control, grover = self.compare()
        self.assertEqual(control["iteration"], 0)
        self.assertEqual(grover["iteration"], 2)
        self.assertAlmostEqual(grover["off_raw_pct"], 55)
        self.assertAlmostEqual(grover["on_raw_pct"], 60)
        self.assertAlmostEqual(grover["dd_raw_pp"], 5)
        self.assertAlmostEqual(grover["off_corrected_pct"], 55 / 0.9)
        self.assertAlmostEqual(grover["on_corrected_pct"], 60 / 0.9)

    def test_rejects_mismatched_calibration_set(self):
        self.on["calibration_set_id"] = "different-set"
        with self.assertRaisesRegex(ValueError, "calibration_set_id"):
            self.compare()

    def test_rejects_missing_round(self):
        self.on["experiment_counts"].pop()
        with self.assertRaisesRegex(ValueError, "Incompatible circuit settings"):
            self.compare()

    def test_rejects_changed_physical_qubit_order(self):
        for entry in self.on["experiment_counts"]:
            entry["physical_key_qubits"].reverse()
        calibrations = self.on["readout_calibration_counts"]
        calibrations["12,14,3,7"] = calibrations.pop("7,3,14,12")
        with self.assertRaisesRegex(ValueError, "Incompatible circuit settings"):
            self.compare()

    def test_rejects_missing_readout_counts(self):
        self.on["readout_calibration_counts"] = {}
        with self.assertRaisesRegex(ValueError, "7,3,14,12"):
            self.compare()

    def test_uses_each_jobs_own_readout_calibration(self):
        self.on["readout_calibration_counts"]["7,3,14,12"]["one"] = {"1111": 100}
        grover = self.compare()[1]
        self.assertAlmostEqual(grover["off_corrected_pct"], 55 / 0.9)
        self.assertAlmostEqual(grover["on_corrected_pct"], grover["on_raw_pct"])

    def test_rejects_different_calibration_circuit_sets(self):
        self.on["full_readout_calibration_counts"] = {"7,3,14,12": {}}
        with self.assertRaisesRegex(ValueError, "readout_calibration_states"):
            self.compare()

    def test_rejects_reversed_dd_settings(self):
        self.off, self.on = self.on, self.off
        with self.assertRaisesRegex(ValueError, "DD-OFF, DD-ON order"):
            self.compare()


if __name__ == "__main__":
    unittest.main()

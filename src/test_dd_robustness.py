import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from src.analyze_dd_robustness import block_contrast, load_study, summarize_blocks, write_report
from src.classical_search import PLAINTEXT, encrypt
from src.grover_circuit import ideal_success_probability
from src.grover_dd_robustness import (
    DD_ORDER, IMPLEMENTATION, KEYS, ROUNDS, check_limits, job_plan, run_jobs, timeline_of,
)


class DesignTests(unittest.TestCase):
    def test_plan_is_balanced_by_count_and_mean_position(self):
        plan = job_plan()
        self.assertEqual(len(plan), 16)
        for block in range(1, 5):
            jobs = [job for job in plan if job["block"] == block]
            self.assertEqual(tuple(job["dd"] for job in jobs), DD_ORDER)
            self.assertEqual(sum(j["position"] for j in jobs if j["dd"]),
                             sum(j["position"] for j in jobs if not j["dd"]))

    def test_counterbalanced_order_reverses_even_blocks_and_preserves_position_balance(self):
        plan = job_plan(counterbalanced=True)
        for block in range(1, 5):
            jobs = [job for job in plan if job["block"] == block]
            expected = DD_ORDER if block % 2 else tuple(not value for value in DD_ORDER)
            self.assertEqual(tuple(job["dd"] for job in jobs), expected)
            self.assertEqual(sum(j["position"] for j in jobs if j["dd"]),
                             sum(j["position"] for j in jobs if not j["dd"]))
            rows = [dict(dd=j["dd"], hits=600 if j["dd"] else 500, shots=1024)
                    for j in jobs]
            effect, lower, upper = block_contrast(rows)
            self.assertAlmostEqual(effect, 100 * 100 / 1024)
            self.assertLess(lower, effect)
            self.assertGreater(upper, effect)

    def test_known_limits_are_checked_before_submitting(self):
        for circuits, shots in ((7, None), (8, 1023)):
            with self.subTest(circuits=circuits, shots=shots), self.assertRaises(ValueError):
                check_limits(SimpleNamespace(max_circuits=circuits,
                                             options=SimpleNamespace(max_shots=shots)), 8)

    def test_ideal_recovery_for_every_planned_key_and_round(self):
        for key in KEYS:
            for rounds, ideal in ((0, 0.0625), (2, 0.908447265625)):
                with self.subTest(key=key, rounds=rounds):
                    p = ideal_success_probability(PLAINTEXT, encrypt(key, PLAINTEXT), rounds,
                                                  [key], implementation=IMPLEMENTATION)
                    self.assertAlmostEqual(p, ideal)

    def test_iqm_timeline_models_are_serialized(self):
        timestamp = datetime(2026, 12, 12, tzinfo=timezone.utc)
        entry = Mock()
        entry.model_dump.return_value = {"status": "execution_started", "source": "executor",
                                         "timestamp": timestamp.isoformat()}
        result = Mock()
        result.to_dict.return_value = {"timeline": [entry]}
        times, entries = timeline_of(result)
        self.assertEqual(times, {"execution_started": timestamp.isoformat()})
        self.assertEqual(entries[0]["source"], "executor")
        result.to_dict.return_value = {}
        self.assertEqual(timeline_of(result), ({}, []))

    def test_block_contrast_weights_jobs_equally_and_rejects_reordering(self):
        rows = [dict(dd=dd, hits=hits, shots=shots) for dd, hits, shots in
                zip(DD_ORDER, (50, 60, 120, 400), (100, 100, 200, 1000))]
        delta, low, high = block_contrast(rows)
        self.assertAlmostEqual(delta, 15)
        self.assertLess(low, delta)
        self.assertGreater(high, delta)
        with self.assertRaises(ValueError):
            block_contrast(rows[1:])

    def test_mocked_runner_and_analysis_preserve_jobs_and_controls(self):
        # Synthetic counts exercise file and statistical paths without a live backend.
        circuits = [dict(kind="grover", key=key, rounds=rounds) for key in KEYS for rounds in ROUNDS]
        circuits += [dict(kind="calibration", prepared=state) for state in ("0000", "1111")]
        plan = {"jobs": job_plan(), "circuits": circuits, "shots_per_circuit": 1024,
                "requested_calibration_set_id": "test-cal", "compiled_circuit_sha256": "synthetic"}
        backend = Mock()
        next_index = 0
        completed = []

        def run(*args, **kwargs):
            nonlocal next_index
            self.assertEqual(len(completed), next_index)
            index = next_index
            next_index += 1
            job = Mock()
            job.job_id.return_value = f"mock-job-{index}"

            def result():
                completed.append(index)
                data = Mock()
                data.success = True
                data.results = [SimpleNamespace(calibration_set_id="test-cal")]
                data.to_dict.return_value = {"timeline": {
                    "execution_started": f"2026-12-12T00:{index:02d}:00+00:00"}}
                data.get_counts.side_effect = [
                    {f"{entry['key']:04b}": 64 if entry["rounds"] == 0 else
                     (600 if DD_ORDER[index % 4] else 500),
                     "0000": 960 if entry["rounds"] == 0 else
                     (424 if DD_ORDER[index % 4] else 524)}
                    if entry["kind"] == "grover" else {entry["prepared"]: 1024}
                    for entry in circuits]
                return data

            job.result.side_effect = result
            return job

        backend.run.side_effect = run
        with TemporaryDirectory() as temporary:
            run_jobs(backend, plan, [object()] * len(circuits), Path(temporary))
            directory = next(Path(temporary).iterdir())
            self.assertEqual(len(list(directory.glob("*.csv"))), 16)
            self.assertEqual(len(list(directory.glob("*.submitted.json"))), 16)
            rows, blocks, excluded = load_study(directory)
            self.assertEqual(len(rows), 96)
            self.assertEqual(rows[0]["execution_rank_within_block"], 1)
            self.assertFalse(excluded)
            summaries = summarize_blocks(rows, blocks)
            self.assertEqual(len(summaries), 24)
            self.assertEqual(summaries[0]["raw_off_pct"], 6.25)
            self.assertEqual(summaries[0]["dd_raw_pp"], 0)
            self.assertAlmostEqual(summaries[1]["dd_raw_pp"], 100 / 1024 * 100)
            self.assertAlmostEqual(summaries[1]["on_readout_shift_pp"], 0)
            report = Path(temporary) / "report"
            write_report(report, rows, summaries, excluded)
            self.assertTrue((report / "per_block_key.csv").is_file())
            self.assertEqual(len(list(report.glob("*.png"))), 4)
            path = directory / "block04_job04.counts.json"
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["execution_calibration_set_ids"] = ["different"]
            path.write_text(json.dumps(payload), encoding="utf-8")
            rows, blocks, excluded = load_study(directory)
            self.assertEqual(len(rows), 96)
            self.assertEqual(blocks, [1, 2, 3])
            self.assertIn("calibration", excluded[4])


if __name__ == "__main__":
    unittest.main()

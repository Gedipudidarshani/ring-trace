"""
Tests for the measured benchmark. These assert PROPERTIES of an honest evaluation
(determinism, measured latency, ground-truth labels, known failures reported), not the
literal marketing strings the v1.0 tests checked.
"""

import unittest
from backend.evaluation.benchmark import BenchmarkRunner
from backend.data.generator import generate_suite


class TestBenchmarkRunner(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.r = BenchmarkRunner.run_all_baselines(seed=42)

    @staticmethod
    def _num(cell: str) -> float:
        return float(cell.split("%")[0])

    def row(self, needle):
        return next(x for x in self.r["comparative_metrics_table"] if needle in x["metric"])

    def test_suite_is_labelled_and_includes_hard_cases(self):
        self.assertEqual(self.r["suite"]["presets"], 4)
        self.assertGreaterEqual(self.r["cases_evaluated"], 60)
        self.assertEqual(set(self.r["suite"]["label_counts"]), {"suspicious", "benign", "defective"})
        self.assertTrue(any(v["hard"] for v in self.r["results_by_case"].values()))

    def test_deterministic_for_a_seed_and_seed_sensitive_generation(self):
        again = BenchmarkRunner.run_all_baselines(seed=42)
        strip = lambda t: [{k: v for k, v in row.items()} for row in t if "latency" not in row["metric"]]
        self.assertEqual(strip(again["comparative_metrics_table"]), strip(self.r["comparative_metrics_table"]))
        a = [t.amount for c in generate_suite(seed=1) for t in c["transactions"]]
        b = [t.amount for c in generate_suite(seed=2) for t in c["transactions"]]
        self.assertNotEqual(a, b)

    def test_latency_is_measured_not_constant(self):
        lat = {v["ringtrace"]["latency_ms"] for v in self.r["results_by_case"].values()}
        self.assertGreater(len(lat), 5)                       # real timings vary
        self.assertNotIn(85.0, lat)                           # the old hard-coded value

    def test_adversarial_layer_helps_where_it_should(self):
        acc = self.row("Overall decision accuracy")
        self.assertGreater(self._num(acc["ringtrace"]), self._num(acc["detector_only"]))
        fe = self.row("False-escalation")
        self.assertLess(self._num(fe["ringtrace"]), self._num(fe["detector_only"]))
        self.assertEqual(self._num(self.row("Corrupt-record")["ringtrace"]), 100.0)
        self.assertEqual(self._num(self.row("Corrupt-record")["detector_only"]), 0.0)

    def test_no_suspicious_case_is_silently_closed(self):
        self.assertEqual(self._num(self.row("DANGEROUS")["ringtrace"]), 0.0)

    def test_known_limitations_are_reported_not_hidden(self):
        missed = {m["archetype"] for m in self.r["ringtrace_misclassified"]}
        self.assertIn("quick_merchant_payout", missed)        # documented false positive
        self.assertIn("slow_drip_layering", missed)           # documented evasion weakness
        self.assertNotIn("payroll_mimic", missed)             # fixed by the Defender's falsification test

    def test_validator_redteam(self):
        rt = self.r["validator_redteam"]
        self.assertTrue(rt["overall_attack_catch_rate"].startswith("100%"))
        self.assertTrue(rt["false_reject_rate_on_clean_case_claims"].startswith("0%"))


if __name__ == "__main__":
    unittest.main()

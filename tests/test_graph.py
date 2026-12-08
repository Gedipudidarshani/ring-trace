"""
Tests for Temporal Transaction Graph & Pattern Detectors
"""

import unittest
from backend.models.schemas import Transaction
from backend.graph.temporal_graph import TemporalTransactionGraph
from backend.graph.detectors import CandidatePatternDetector
from backend.data.sample_cases import get_case_mule_ring, get_case_payroll_false_positive


class TestTemporalGraph(unittest.TestCase):

    def setUp(self):
        self.mule_txs = get_case_mule_ring()
        self.graph = TemporalTransactionGraph(self.mule_txs)
        self.detector = CandidatePatternDetector(self.graph)

    def test_node_in_out_degree_and_volume(self):
        """Verify accounts receive correct in/out degree and balance aggregations."""
        origin_node = self.graph.nodes["ACC-ORIGIN-01"]
        self.assertEqual(origin_node["out_degree"], 1)
        self.assertEqual(origin_node["in_degree"], 1)
        self.assertEqual(origin_node["total_out"], 485000.0)
        self.assertEqual(origin_node["total_in"], 455000.0)

    def test_cycle_detection(self):
        """Verify that circular flow A -> B -> C -> D -> E -> A is correctly discovered."""
        cycles = self.graph.find_temporal_cycles(max_hops=6)
        self.assertTrue(len(cycles) >= 1)
        
        cycle = cycles[0]
        self.assertEqual(cycle["hop_count"], 5)
        self.assertEqual(cycle["accounts"][0], cycle["accounts"][-1])
        self.assertEqual(cycle["accounts"][0], "ACC-ORIGIN-01")

    def test_time_respecting_paths(self):
        """Verify that discovered paths strictly respect causality t_i <= t_{i+1}."""
        paths = self.graph.find_time_respecting_paths(max_hops=6, max_window_hours=48.0)
        self.assertTrue(len(paths) > 0)
        for p in paths:
            self.assertTrue(p.is_chronological)
            self.assertTrue(p.total_duration_hours >= 0)

    def test_rapid_pass_through_detection(self):
        """Verify that intermediary accounts with rapid fund forwarding are flagged."""
        patterns = self.detector.detect_rapid_pass_through()
        self.assertTrue(len(patterns) >= 1)
        p = patterns[0]
        self.assertEqual(p.pattern_type, "rapid_pass_through")
        self.assertIn("transit_delay_hours", p.metrics)
        self.assertTrue(p.metrics["transit_delay_hours"] <= 6.0)

    def test_fan_out_detection(self):
        """Verify corporate payroll fan-out detection."""
        payroll_txs = get_case_payroll_false_positive()
        p_graph = TemporalTransactionGraph(payroll_txs)
        p_detector = CandidatePatternDetector(p_graph)
        fan_outs = p_detector.detect_fan_out()
        self.assertTrue(len(fan_outs) >= 1)
        self.assertEqual(fan_outs[0].metrics["distributor_account"], "ACC-PAYROLL-DISBURSE")


class TestGraphCorrectness(unittest.TestCase):
    """Regression tests for bugs found in the v1.0 audit."""

    @staticmethod
    def _tx(i, s_, d, amt, ts, memo=None):
        return Transaction(transaction_id=f"T{i}", timestamp=ts, source_account=s_, destination_account=d,
                           amount=amt, source_record_id=f"S{i}", narrative_memo=memo)

    def test_lexicon_uses_word_boundaries(self):
        from backend.evidence.lexicon import commercial_keywords_in
        self.assertEqual(commercial_keywords_in("apparent current transparent parent"), [])  # 'rent' inside words
        self.assertEqual(commercial_keywords_in("Monthly RENT and Salary"), ["rent", "salary"])
        self.assertEqual(commercial_keywords_in("Settlement trf"), [])  # mule cover text, not evidence

    def test_endpoints_carry_no_retention_signal(self):
        g = TemporalTransactionGraph(get_case_payroll_false_positive())
        self.assertEqual(g.compute_account_retention("ACC-CORP-PARENT")["classification"], "endpoint")
        self.assertEqual(g.compute_account_retention("ACC-EMP-101")["classification"], "endpoint")

    def test_recurrence_requires_a_common_counterparty(self):
        txs = [self._tx(1, "A", "B", 5000, "2026-11-01T10:00:00Z"), self._tx(2, "C", "D", 5000, "2026-11-02T10:00:00Z")]
        self.assertEqual(TemporalTransactionGraph(txs).detect_amount_clustering(), [])  # unrelated same amount

    def test_fan_in_window_is_enforced(self):
        spread = [self._tx(i, f"S{i}", "HUB", 1000 + i, f"2026-11-{1 + 3 * i:02d}T10:00:00Z") for i in range(4)]  # every 3 days
        self.assertEqual(CandidatePatternDetector(TemporalTransactionGraph(spread)).detect_fan_in(), [])
        burst = [self._tx(i, f"S{i}", "HUB", 1000 + i, f"2026-11-01T1{i}:00:00Z") for i in range(4)]
        self.assertEqual(len(CandidatePatternDetector(TemporalTransactionGraph(burst)).detect_fan_in()), 1)

    def test_layering_requires_value_conservation(self):
        unrelated = [self._tx(1, "A", "B", 900000, "2026-11-01T08:00:00Z"),
                     self._tx(2, "B", "C", 1200, "2026-11-01T09:00:00Z"),
                     self._tx(3, "C", "D", 700000, "2026-11-01T10:00:00Z")]
        pats = CandidatePatternDetector(TemporalTransactionGraph(unrelated)).detect_layering_chains()
        self.assertEqual(pats, [])

    def test_slow_chain_is_still_detected(self):
        txs = [self._tx(i, f"A{i}", f"A{i + 1}", 100000 - i * 500, f"2026-11-{1 + i * 2:02d}T08:00:00Z") for i in range(5)]
        pats = CandidatePatternDetector(TemporalTransactionGraph(txs)).detect_layering_chains()
        self.assertTrue(pats and pats[0].metrics["time_scale"] == "slow")

    def test_malformed_input_is_rejected_at_the_schema(self):
        with self.assertRaises(ValueError):
            Transaction(transaction_id="X", timestamp="not-a-date", source_account="A", destination_account="B",
                        amount=1.0, source_record_id="S")
        with self.assertRaises(ValueError):
            Transaction(transaction_id="X", timestamp="2026-11-01T00:00:00Z", source_account="A",
                        destination_account="B", amount=float("nan"), source_record_id="S")


if __name__ == "__main__":
    unittest.main()

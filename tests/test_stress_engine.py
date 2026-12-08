"""
Tests for Stress Test Engine & Pivotal Evidence Sensitivity
"""

import unittest
from backend.evidence.evidence_pack import EvidencePackBuilder
from backend.stress_tests.engine import StressTestEngine
from backend.agents.prosecutor import ProsecutorAgent
from backend.agents.defender import DefenderAgent
from backend.models.schemas import Transaction
from backend.data.sample_cases import get_case_mule_ring, get_case_planted_defects


class TestStressTestEngine(unittest.TestCase):

    def test_ring_is_robust_under_leave_one_out(self):
        """Removing any one ring edge breaks the cycle, but independent layering/pass-through survive."""
        txs = get_case_mule_ring()
        pack = EvidencePackBuilder.build_evidence_pack("RT-1042", txs)
        pros = ProsecutorAgent(pack).build_suspicious_claims()
        dc, _ = DefenderAgent(pack).execute_read_only_tools()
        sens = next(t for t in StressTestEngine(pack).run_all_stress_tests(pros, dc)
                    if t.test_name == "pivotal_evidence_sensitivity")
        self.assertEqual(sens.status, "PASSED")
        self.assertFalse(sens.sensitivity_impact["is_case_fragile"])
        self.assertEqual(sens.sensitivity_impact["sole_support_transactions"], [])
        self.assertTrue(sens.sensitivity_impact["cycle_broken_on_removal"])  # still disclosed

    def test_single_chain_is_flagged_fragile(self):
        """A minimal 3-hop chain rests on every link: removing any one leaves no alert at all."""
        t = lambda i, s_, d, hh: Transaction(transaction_id=f"T{i}", timestamp=f"2026-11-01T{hh}:00:00Z",
                                             source_account=s_, destination_account=d, amount=100000.0,
                                             source_record_id=f"S{i}")
        txs = [t(1, "A", "B", "08"), t(2, "B", "C", "20"), t(3, "C", "D", "23")]
        pack = EvidencePackBuilder.build_evidence_pack("CHAIN", txs)
        sens = StressTestEngine(pack).test_pivotal_evidence_sensitivity()
        self.assertEqual(sens.status, "SENSITIVE")
        self.assertTrue(sens.sensitivity_impact["sole_support_transactions"])

    def test_planted_defects_detection(self):
        """
        Verify that planted defects (time travel timestamp and negative amount)
        are successfully caught by Stress Tests 1 & 2.
        """
        defect_txs = get_case_planted_defects()
        evidence_pack = EvidencePackBuilder.build_evidence_pack("RT-4088", defect_txs)
        
        pros = ProsecutorAgent(evidence_pack).build_suspicious_claims()
        def_claims, _ = DefenderAgent(evidence_pack).execute_read_only_tools()

        engine = StressTestEngine(evidence_pack)
        results = engine.run_all_stress_tests(pros, def_claims)
        
        prov_test = next(t for t in results if t.test_name == "provenance_integrity")
        self.assertEqual(prov_test.status, "FAILED")
        self.assertTrue(any(v["type"] == "non_positive_amount" for v in prov_test.violations))
        temporal = next(t for t in results if t.test_name == "temporal_consistency")
        self.assertEqual(temporal.status, "FAILED")
        self.assertEqual(temporal.violations[0]["violating_tx_pair"], ["TX-DEFECT-002", "TX-DEFECT-001"])

    def test_ring_closing_leg_is_not_a_false_chronology_alarm(self):
        pack = EvidencePackBuilder.build_evidence_pack("RT-1042", get_case_mule_ring())
        self.assertEqual(StressTestEngine(pack).test_temporal_consistency().status, "PASSED")

    def test_duplicate_ids_and_tampered_evidence_are_caught(self):
        txs = get_case_mule_ring()
        pack = EvidencePackBuilder.build_evidence_pack("RT-1042", txs)
        txs[1].transaction_id = txs[0].transaction_id        # duplicate id
        txs[2].source_record_id = txs[3].source_record_id     # double-counted source record
        txs[4].amount += 1.0                                  # post-freeze tampering
        prov = StressTestEngine(pack).test_provenance_integrity([], [])
        kinds = {v["type"] for v in prov.violations}
        self.assertTrue({"duplicate_transaction_id", "duplicate_source_record", "evidence_hash_mismatch"} <= kinds)


if __name__ == "__main__":
    unittest.main()

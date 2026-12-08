"""
End-to-End Pipeline Integration Test
"""

import unittest
from backend.agents.orchestrator import InvestigationOrchestrator
from backend.data.sample_cases import (
    get_case_mule_ring, get_case_payroll_false_positive, get_case_smurf_aggregation, get_case_planted_defects)
from backend.audit import verify_chain


class TestE2EPipeline(unittest.TestCase):

    def test_full_pipeline_mule_ring(self):
        """Runs the entire pipeline on RT-1042 and verifies CERP generation and audit log."""
        txs = get_case_mule_ring()
        orchestrator = InvestigationOrchestrator("RT-1042", txs)
        res = orchestrator.run_investigation()

        # Check evidence pack
        self.assertEqual(res.evidence_pack.case_id, "RT-1042")
        self.assertTrue(len(res.evidence_pack.transactions) == 5)
        self.assertTrue(len(res.evidence_pack.patterns) >= 1)

        # Check claims
        self.assertTrue(len(res.prosecutor_claims) >= 1)
        self.assertTrue(len(res.defender_claims) >= 1)

        # Check CERP
        cerp = res.cerp
        self.assertEqual(cerp.case_id, "RT-1042")
        self.assertEqual(cerp.provenance_status, "VERIFIED")
        self.assertEqual(cerp.chronology_status, "VERIFIED")
        # A cycle with independent layering/pass-through evidence is a robust escalation.
        self.assertEqual(cerp.suggested_workflow_status, "ESCALATE_FOR_HUMAN_REVIEW")
        self.assertIn("ROBUST", cerp.sensitivity_result)
        self.assertIsNotNone(cerp.pivotal_dependency)

        # Check audit trail
        self.assertTrue(len(res.audit_events) >= 8)
        actions = [e.action for e in res.audit_events]
        self.assertIn("INGESTION_STARTED", actions)
        self.assertIn("EVIDENCE_PACK_FROZEN", actions)
        self.assertIn("INVESTIGATION_PLAN_CREATED", actions)
        self.assertIn("DETERMINISTIC_VALIDATION_COMPLETED", actions)
        self.assertIn("INVESTIGATION_COMPLETED", actions)

    def test_full_pipeline_payroll_reconciliation(self):
        """Runs the pipeline on the payroll scenario RT-2091 and verifies Defender tool discoveries."""
        txs = get_case_payroll_false_positive()
        orchestrator = InvestigationOrchestrator("RT-2091", txs)
        res = orchestrator.run_investigation()

        def_types = [c.claim_type for c in res.defender_claims]
        self.assertIn("recurring_flow", def_types)
        self.assertIn("commercial_context", def_types)
        self.assertIn("funding_reconciliation", def_types)

        cerp = res.cerp
        self.assertEqual(cerp.alternative_hypothesis_status, "PLAUSIBLE")
        self.assertEqual(cerp.suggested_workflow_status, "CLOSURE_REVIEW")  # was ESCALATE before the fix
        self.assertTrue(len(cerp.contradictions) >= 1)
        self.assertIn("payroll", cerp.targeted_evidence_requests[0].lower())

    def test_smurfing_detected_and_not_falsely_exculpated(self):
        res = InvestigationOrchestrator("RT-3015", get_case_smurf_aggregation()).run_investigation()
        types = {p.pattern_type for p in res.evidence_pack.patterns}
        self.assertIn("aggregate_pass_through", types)   # 4 x ~96k in, 380k out
        self.assertIn("structuring", types)               # all just under 100k
        # No fabricated exculpatory evidence for a mule collector.
        self.assertEqual([c.claim_type for c in res.defender_claims], ["gap_observation"])
        self.assertEqual(res.rejected_claims, [])         # 'ACC-MULE-COLLECTOR' must not trip the intent-word rule
        self.assertEqual(res.cerp.suggested_workflow_status, "ESCALATE_FOR_HUMAN_REVIEW")

    def test_planted_defects_withhold_escalation(self):
        res = InvestigationOrchestrator("RT-4088", get_case_planted_defects()).run_investigation()
        by_name = {t.test_name: t for t in res.stress_test_results}
        self.assertEqual(by_name["provenance_integrity"].status, "FAILED")
        # Regression: this used to PASS because it only re-checked graph-built (always ordered) paths.
        self.assertEqual(by_name["temporal_consistency"].status, "FAILED")
        self.assertEqual(res.cerp.suggested_workflow_status, "INSUFFICIENT_EVIDENCE")

    def test_audit_trail_is_tamper_evident(self):
        res = InvestigationOrchestrator("RT-1042", get_case_mule_ring()).run_investigation()
        self.assertTrue(verify_chain(res.audit_events))
        res.audit_events[2].details["tampered"] = True
        self.assertFalse(verify_chain(res.audit_events))


if __name__ == "__main__":
    unittest.main()

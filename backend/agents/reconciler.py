"""
RingTrace: Reconciliation Agent
Synthesizes verified Prosecutor claims, Defender counter-claims, stress test outcomes,
and explicit unknowns into a balanced, transparent case assessment.
Does NOT force a guilty/innocent binary or compute an artificial "guilt score".
"""

from typing import List, Dict, Any, Optional
from backend.models.schemas import (
    EvidencePack, 
    StructuredClaim, 
    StressTestResult, 
    CERPReport
)


class ReconciliationAgent:
    """
    Reconciles evidence and diagnostic stress tests.
    Determines actionable post-alert workflow recommendations for compliance teams.
    """

    def __init__(
        self,
        evidence_pack: EvidencePack,
        verified_prosecutor_claims: List[StructuredClaim],
        verified_defender_claims: List[StructuredClaim],
        stress_tests: List[StressTestResult],
        legitimacy_indicators: Optional[Dict[str, Dict[str, Any]]] = None
    ):
        self.legitimacy_indicators = legitimacy_indicators or {}
        self.evidence_pack = evidence_pack
        self.prosecutor_claims = verified_prosecutor_claims
        self.defender_claims = verified_defender_claims
        self.stress_tests = stress_tests

    def reconcile(self) -> Dict[str, Any]:
        """Synthesizes the case findings into the CERP recommendation."""
        # Find test results
        prov_test = next((t for t in self.stress_tests if t.test_name == "provenance_integrity"), None)
        chrono_test = next((t for t in self.stress_tests if t.test_name == "temporal_consistency"), None)
        comp_test = next((t for t in self.stress_tests if t.test_name == "competing_hypotheses"), None)
        contra_test = next((t for t in self.stress_tests if t.test_name == "contradictions_and_gaps"), None)
        sens_test = next((t for t in self.stress_tests if t.test_name == "pivotal_evidence_sensitivity"), None)

        provenance_ok = (prov_test.status == "PASSED") if prov_test else False
        chrono_ok = (chrono_test.status == "PASSED") if chrono_test else False
        is_sensitive = (sens_test.status == "SENSITIVE") if sens_test else False

        # Check contradictions
        contradictions = []
        if contra_test and contra_test.violations:
            for v in contra_test.violations:
                contradictions.append(v.get("contradiction", "Unspecified contradiction"))

        # ---- Strength of the alternative (legitimate) explanation: count of computed indicators.
        refuted = bool((self.legitimacy_indicators.get("alternative_refuted") or {}).get("present"))
        alt_count = 0 if refuted else sum(
            1 for k, v in self.legitimacy_indicators.items() if k != "alternative_refuted" and v.get("present"))
        batch_core = bool((self.legitimacy_indicators.get("recurring_batch") or {}).get("present"))
        strong_alt = alt_count >= 3 and batch_core
        has_substantive_alternative = alt_count >= 2

        # ---- Hard suspicious structure that a payroll-like story does NOT explain away.
        pattern_types = {p.pattern_type for p in self.evidence_pack.patterns}
        # Fan-in/fan-out describe hub TOPOLOGY and are shared by payroll, merchants and mules alike.
        # Anything that shows funds MOVING ONWARD (cycling, chaining, pass-through, structuring)
        # is flow-through behaviour that a legitimacy story about the hub cannot explain away.
        hard_suspicious = bool(pattern_types - {"fan_in_aggregation", "fan_out_distribution"})

        # ---- Workflow decision (explicit, ordered rules; the human always decides).
        if not provenance_ok or not chrono_ok:
            workflow_status = "INSUFFICIENT_EVIDENCE"
            explanation = (
                "Case contains provenance or chronology anomalies in the source records. "
                "Investigation halted before escalation; the data must be audited first."
            )
        elif not self.evidence_pack.patterns:
            workflow_status = "INSUFFICIENT_EVIDENCE"
            explanation = (
                "No suspicious structure could be reproduced from the supplied records, so the alert cannot be "
                "substantiated or refuted. Obtain a wider transaction window before any decision."
            )
        elif refuted and not hard_suspicious:
            workflow_status = "ESCALATE_FOR_HUMAN_REVIEW"
            explanation = "The Defender's own falsification test refuted the legitimate-batch explanation. Escalated."
        elif strong_alt and not hard_suspicious:
            workflow_status = "CLOSURE_REVIEW"
            explanation = (
                f"{alt_count} independent legitimacy indicators (recurring fixed batch, reconciled funding, cadence, "
                "commercial memos) and no cycle/structuring/aggregation structure. Recommend closure review, "
                "CONTINGENT on the documents listed under Targeted Evidence Requests."
            )
        elif pattern_types <= {"fan_in_aggregation", "fan_out_distribution"} and not hard_suspicious:
            workflow_status = "REQUEST_MORE_INFORMATION"
            explanation = (
                "Only hub topology (fan-in/fan-out) was observed, with no onward movement, cycling or "
                "sub-threshold structuring. Topology alone describes merchants, payroll and aggregators as readily as "
                "mules, so it is not actionable evidence; request account purpose and counterparty documents."
            )
        elif is_sensitive:
            workflow_status = "REQUEST_MORE_INFORMATION"
            explanation = (
                "The alert rests on a single transaction: removing it alone leaves no pattern. Evidence is too "
                "fragile to escalate or close; obtain corroborating records first."
            )
        elif alt_count >= 1:
            workflow_status = "REQUEST_MORE_INFORMATION"
            explanation = (
                f"Suspicious structure is present but {alt_count} legitimacy indicator(s) were found. The "
                "competing explanation cannot be ruled out from transaction data; request the targeted documents."
            )
        else:
            workflow_status = "ESCALATE_FOR_HUMAN_REVIEW"
            explanation = (
                ("The Defender's legitimate-batch explanation was REFUTED by the records (payees immediately forwarded "
                 "funds onward). " if refuted else "No legitimacy indicator found in the available records. ")
                + "Verified flow-through structure that survives the loss of any single transaction. "
                  "Escalated for human determination."
            )

        # Supporting and counter record references
        supporting_records = []
        for c in self.prosecutor_claims:
            supporting_records.extend(c.transaction_ids)
        supporting_records = list(set(supporting_records))

        counter_records = []
        for c in self.defender_claims:
            counter_records.extend(c.transaction_ids)
        counter_records = list(set(counter_records))

        # Pivotal transaction ID
        pivotal_tx_id = sens_test.pivotal_transaction_id if sens_test else None

        # Extract Targeted Evidence Acquisition Requests (TEAR) from Defender
        targeted_requests = []
        for c in self.defender_claims:
            if hasattr(c, "targeted_evidence_requests") and c.targeted_evidence_requests:
                targeted_requests.extend(c.targeted_evidence_requests)
        targeted_requests = list(dict.fromkeys(targeted_requests))  # preserve order while deduping

        reconciliation_summary = {
            "suggested_workflow_status": workflow_status,
            "workflow_explanation": explanation,
            "provenance_status": "VERIFIED" if provenance_ok else "COMPROMISED",
            "chronology_status": "VERIFIED" if chrono_ok else "VIOLATED",
            "graph_path_status": "VALID" if (self.evidence_pack.paths and chrono_ok) else "BROKEN_OR_EMPTY",
            "suspicious_hypothesis": (
                self.prosecutor_claims[0].statement 
                if self.prosecutor_claims 
                else "No suspicious hypothesis formulated."
            ),
            "suspicious_hypothesis_status": (
                "UNVERIFIED" if not self.prosecutor_claims else ("WEAKENED" if strong_alt else "SUPPORTED")),
            "supporting_records": supporting_records,
            "alternative_hypothesis": (
                self.defender_claims[0].statement 
                if self.defender_claims 
                else "No alternative hypothesis formulated."
            ),
            "alternative_hypothesis_status": (
                "PLAUSIBLE" if has_substantive_alternative
                else ("WEAK_SUPPORT" if alt_count == 1 else "NO_SUPPORT_FOUND")),
            "legitimacy_indicator_count": alt_count,
            "counter_records": counter_records,
            "contradictions": contradictions,
            "missing_context_unknowns": self.evidence_pack.missing_fields,
            "targeted_evidence_requests": targeted_requests,
            "pivotal_dependency": pivotal_tx_id,
            "sensitivity_result": (
                f"SENSITIVE: the alert collapses if '{pivotal_tx_id}' is removed; it rests on a single transaction."
                if is_sensitive
                else f"ROBUST: the alert survives removal of any single transaction (most influential: '{pivotal_tx_id}')."
            )
        }

        return reconciliation_summary

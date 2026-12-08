"""
RingTrace: Case Evidence Stress-Testing Engine
Executes the 5 case-level stress tests specified in Section 5 of the Blueprint:
1. Provenance Integrity
2. Temporal Consistency
3. Competing Hypothesis Test
4. Contradiction & Missing-Context Test
5. Pivotal-Evidence Sensitivity (Controlled perturbation & fragility diagnosis)
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from backend.models.schemas import (
    Transaction, 
    EvidencePack, 
    StructuredClaim, 
    StressTestResult, 
    DetectedPattern
)
from backend.graph.temporal_graph import TemporalTransactionGraph, parse_iso
from backend.graph.detectors import CandidatePatternDetector
from backend.evidence.evidence_pack import compute_evidence_hash
from backend.evidence.lexicon import commercial_keywords_in


class StressTestEngine:
    """
    Orchestrates the 5 case-level stress tests.
    Produces unambiguous pass/fail/challenged/sensitive findings.
    """

    # Leave-one-out re-detection is O(candidates x graph); bound it for large cases.
    MAX_SENSITIVITY_CANDIDATES = 40

    def __init__(self, evidence_pack: EvidencePack, legitimacy_indicators: Optional[Dict[str, Dict[str, Any]]] = None):
        self.evidence_pack = evidence_pack
        self.tx_list = evidence_pack.transactions
        # last-writer-wins is wrong for duplicated IDs; keep the first and let the test flag the rest
        self.tx_map: Dict[str, Transaction] = {}
        for t in self.tx_list:
            self.tx_map.setdefault(t.transaction_id, t)
        self.legitimacy_indicators = legitimacy_indicators or {}

    def run_all_stress_tests(
        self, 
        prosecutor_claims: List[StructuredClaim], 
        defender_claims: List[StructuredClaim]
    ) -> List[StressTestResult]:
        """Runs the complete suite of 5 stress tests."""
        results = []
        results.append(self.test_provenance_integrity(prosecutor_claims, defender_claims))
        results.append(self.test_temporal_consistency())
        results.append(self.test_competing_hypotheses(prosecutor_claims, defender_claims))
        results.append(self.test_contradictions_and_missing_context(prosecutor_claims, defender_claims))
        results.append(self.test_pivotal_evidence_sensitivity())
        return results

    def test_provenance_integrity(
        self, 
        prosecutor_claims: List[StructuredClaim], 
        defender_claims: List[StructuredClaim]
    ) -> StressTestResult:
        """
        Stress Test 1: Provenance Integrity
        Verifies transaction record identifiers, amounts, timestamps, and deduplication.
        """
        violations = []
        checked = 0
        passed = 0

        # Re-verify the frozen snapshot: recompute the SHA-256 and compare to the sealed value.
        checked += 1
        recomputed = compute_evidence_hash(self.evidence_pack.case_id, self.tx_list)
        if recomputed != self.evidence_pack.provenance_hash:
            violations.append({"type": "evidence_hash_mismatch",
                               "detail": "Evidence pack content no longer matches its sealed SHA-256."})
        else:
            passed += 1

        seen_ids, seen_src = set(), set()
        currencies = {t.currency for t in self.tx_list}
        if len(currencies) > 1:
            violations.append({"type": "mixed_currency", "detail": f"Multiple currencies {sorted(currencies)} "
                                                                     "in one case; amounts are not directly comparable."})
        for tx in self.tx_list:
            checked += 1
            ok = True
            if tx.transaction_id in seen_ids:
                ok = False
                violations.append({"type": "duplicate_transaction_id", "transaction_id": tx.transaction_id,
                                   "detail": "Duplicate transaction ID found in dataset."})
            seen_ids.add(tx.transaction_id)
            if tx.source_record_id in seen_src:
                ok = False
                violations.append({"type": "duplicate_source_record", "transaction_id": tx.transaction_id,
                                   "detail": f"source_record_id '{tx.source_record_id}' reused (possible double-count)."})
            seen_src.add(tx.source_record_id)
            if tx.amount <= 0:
                ok = False
                violations.append({"type": "non_positive_amount", "transaction_id": tx.transaction_id,
                                   "detail": f"Amount {tx.amount} is non-positive."})
            if tx.source_account == tx.destination_account:
                ok = False
                violations.append({"type": "self_transfer", "transaction_id": tx.transaction_id,
                                   "detail": "Source and destination are the same account."})
            if ok:
                passed += 1

        # Check claim citations against source IDs
        all_claims = prosecutor_claims + defender_claims
        for clm in all_claims:
            for tid in clm.transaction_ids:
                checked += 1
                if tid not in self.tx_map:
                    violations.append({
                        "type": "unanchored_claim_citation",
                        "claim_id": clm.claim_id,
                        "transaction_id": tid,
                        "detail": f"Claim references unverified ID '{tid}'."
                    })
                else:
                    passed += 1

        status = "PASSED" if not violations else "FAILED"
        findings = [
            f"Verified {len(self.tx_list)} source transactions against provenance snapshot.",
            f"Validated {len(all_claims)} agent claims against immutable record ledger."
        ]
        if violations:
            findings.append(f"Flagged {len(violations)} provenance violations.")

        return StressTestResult(
            test_id="ST-001",
            test_name="provenance_integrity",
            status=status,
            description="Checks that all cited IDs, amounts, timestamps, and records match exact source data.",
            checked_count=checked,
            passed_count=passed,
            failed_count=len(violations),
            findings=findings,
            violations=violations
        )

    def test_temporal_consistency(self) -> StressTestResult:
        """
        Stress Test 2: Temporal Consistency
        Evaluates whether paths, flows, and rapid pass-throughs satisfy forward time arrow.
        """
        violations = []
        checked = 0
        passed = 0

        # (a) Path re-check (kept as a regression guard on the path builder)
        for p in self.evidence_pack.paths:
            checked += 1
            path_txs = [self.tx_map[tid] for tid in p.transaction_ids if tid in self.tx_map]
            if all(parse_iso(a.timestamp) <= parse_iso(b.timestamp) for a, b in zip(path_txs, path_txs[1:])):
                passed += 1
            else:
                violations.append({"path_id": p.path_id, "detail": "Path involves a chronological violation."})

        # (b) The check that can actually fail: flow-of-funds causality on RAW records.
        graph = TemporalTransactionGraph(self.tx_list)
        anomalies = graph.find_ordering_anomalies()
        checked += len(graph.nodes)
        passed += len(graph.nodes) - len({a["account"] for a in anomalies})
        for a in anomalies:
            violations.append({
                "type": "outflow_precedes_matching_inflow",
                "account": a["account"],
                "violating_tx_pair": [a["outflow_tx"], a["inflow_tx"]],
                "timestamps": [a["outflow_time"], a["inflow_time"]],
                "detail": a["detail"] + " Either the timestamp is corrupt or the account held a prior balance."
            })

        status = "PASSED" if not violations else "FAILED"
        findings = [
            f"Validated {len(self.evidence_pack.paths)} derived paths and flow-of-funds causality on {len(graph.nodes)} accounts.",
            "Time consistency verified: no outflow precedes its matching inflow." if not violations else f"Detected {len(violations)} chronological anomalies in the raw records."
        ]

        return StressTestResult(
            test_id="ST-002",
            test_name="temporal_consistency",
            status=status,
            description="Verifies that transaction sequences and graph flows satisfy strict causal chronology (t_i <= t_{i+1}).",
            checked_count=checked,
            passed_count=passed,
            failed_count=len(violations),
            findings=findings,
            violations=violations
        )

    def test_competing_hypotheses(
        self, 
        prosecutor_claims: List[StructuredClaim], 
        defender_claims: List[StructuredClaim]
    ) -> StressTestResult:
        """
        Stress Test 3: Competing Hypothesis Test
        Checks whether both suspicious AND plausible alternative hypotheses were formulated and tested.
        """
        has_suspicious = any(c.agent_role == "prosecutor" for c in prosecutor_claims)
        has_alternative = any(c.agent_role == "defender" for c in defender_claims)
        
        findings = []
        if has_suspicious:
            kinds = sorted({p.pattern_type for p in self.evidence_pack.patterns}) or ["none"]
            findings.append(f"Suspicious hypothesis constructed from detected indicators: {', '.join(kinds)}.")
        else:
            findings.append("Missing suspicious hypothesis formulation.")

        if has_alternative:
            findings.append(f"Alternative hypothesis tested: Defender presented {len(defender_claims)} counter-claims.")
        else:
            findings.append("No alternative hypothesis formulated by Defender.")

        status = "PASSED" if (has_suspicious and has_alternative) else "CHALLENGED"

        return StressTestResult(
            test_id="ST-003",
            test_name="competing_hypotheses",
            status=status,
            description="Verifies that both suspicious and legitimate alternative explanations were formulated and evaluated.",
            checked_count=2,
            passed_count=2 if status == "PASSED" else 1,
            failed_count=0 if status == "PASSED" else 1,
            findings=findings,
            violations=[]
        )

    def test_contradictions_and_missing_context(
        self, 
        prosecutor_claims: List[StructuredClaim], 
        defender_claims: List[StructuredClaim]
    ) -> StressTestResult:
        """
        Stress Test 4: Contradiction & Missing-Context Test
        Surfaces conflicts between suspicious patterns and legitimate data (e.g. fixed recurring amounts),
        and verifies that uncollected fields are declared as UNKNOWNS rather than assumed.
        """
        contradictions = []
        unknowns = list(self.evidence_pack.missing_fields)

        # Contradictions are the Defender's computed legitimacy indicators (payer-anchored batches,
        # word-boundary commercial memos, funding reconciliation). A repeated amount between two
        # unrelated accounts no longer counts.
        ind = self.legitimacy_indicators
        batch = (ind.get("recurring_batch") or {}).get("evidence")
        if (ind.get("recurring_batch") or {}).get("present") and batch:
            contradictions.append(
                f"Fixed recurring amount: '{batch['anchor_account']}' paid {batch['amount']:,.0f} to "
                f"{batch['distinct_counterparties']} distinct payees. Matches a recurring commercial payment profile."
            )
        memo_ev = (ind.get("commercial_memos") or {}).get("evidence") or {}
        if (ind.get("commercial_memos") or {}).get("present"):
            kws = sorted({k for t in self.tx_list for k in commercial_keywords_in(t.narrative_memo)})
            contradictions.append(
                f"{memo_ev.get('share', 0):.0%} of batch memos carry commercial identifiers {kws}. "
                "Weakens a pure money-mule hypothesis without further customer profiling."
            )
        if (ind.get("funding_reconciles") or {}).get("present"):
            contradictions.append(
                "Hub inflow equals disbursed total (within 1%): a funded, reconciled batch rather than a free-form pass-through."
            )
        if (ind.get("operating_retention") or {}).get("present"):
            contradictions.append(
                f"Account(s) {ind['operating_retention']['evidence']} retain >25% of inflow, unlike a pure conduit."
            )

        status = "CHALLENGED" if contradictions else "PASSED"
        findings = [
            f"Cataloged {len(unknowns)} missing contextual variables (KYC declared purpose, invoice documentation).",
            f"Identified {len(contradictions)} potential contradictory indicators."
        ] + contradictions

        return StressTestResult(
            test_id="ST-004",
            test_name="contradictions_and_gaps",
            status=status,
            description="Detects contradictory evidence (e.g., payroll patterns, fixed amounts) and explicitly registers unknowns.",
            checked_count=len(self.tx_list) + len(unknowns),
            passed_count=len(self.tx_list),
            failed_count=len(contradictions),
            findings=findings,
            violations=[{"contradiction": c} for c in contradictions]
        )

    def test_pivotal_evidence_sensitivity(self) -> StressTestResult:
        """
        Stress Test 5: Pivotal-Evidence Sensitivity (leave-one-out).

        For every transaction that supports a detected pattern, remove it, re-run the FULL
        detector suite and record which patterns disappear. The case is FRAGILE only if some
        single transaction is the sole support of the entire alert (removing it leaves no
        pattern at all). Removing one edge of a cycle always breaks that cycle, so judging
        fragility by the primary pattern alone (the earlier design) flagged every ring as fragile
        even when independent layering/pass-through evidence survived.
        """
        patterns = self.evidence_pack.patterns
        if not patterns:
            return StressTestResult(
                test_id="ST-005", test_name="pivotal_evidence_sensitivity", status="PASSED",
                description="Leave-one-out diagnostic of case dependency on any single transaction.",
                checked_count=0, passed_count=0, failed_count=0,
                findings=["No patterns detected; sensitivity test not applicable."],
                pivotal_transaction_id=None, sensitivity_impact={"is_case_fragile": False, "sole_support_transactions": []})

        supporting = []
        for p in patterns:
            for tid in p.involved_transactions:
                if tid in self.tx_map and tid not in supporting:
                    supporting.append(tid)
        capped = len(supporting) > self.MAX_SENSITIVITY_CANDIDATES
        candidates = sorted(supporting, key=lambda t: self.tx_map[t].amount, reverse=True)[: self.MAX_SENSITIVITY_CANDIDATES]

        orig_ids = {p.pattern_id for p in patterns}
        orig_types = [p.pattern_type for p in patterns]
        impacts = []
        for tid in candidates:
            rest = [t for t in self.tx_list if t.transaction_id != tid]
            new = CandidatePatternDetector(TemporalTransactionGraph(rest)).detect_all_patterns()
            new_types = [p.pattern_type for p in new]
            lost_types = sorted({t for t in orig_types if t not in new_types})
            impacts.append({"tx": tid, "patterns_remaining": len(new), "types_lost": lost_types,
                            "alert_collapses": len(new) == 0,
                            "cycle_broken": "cycle_ring" in orig_types and "cycle_ring" not in new_types})

        sole = [i["tx"] for i in impacts if i["alert_collapses"]]
        is_fragile = bool(sole)
        most = max(impacts, key=lambda i: (len(i["types_lost"]), -i["patterns_remaining"], self.tx_map[i["tx"]].amount))
        pivotal_id = sole[0] if sole else most["tx"]
        pivotal_tx = self.tx_map[pivotal_id]
        piv = next(i for i in impacts if i["tx"] == pivotal_id)
        survived = min(i["patterns_remaining"] for i in impacts)

        sensitivity_details = {
            "pivotal_transaction_id": pivotal_id,
            "amount": pivotal_tx.amount,
            "currency": pivotal_tx.currency,
            "source_account": pivotal_tx.source_account,
            "destination_account": pivotal_tx.destination_account,
            "cycle_broken_on_removal": piv["cycle_broken"],
            "layering_chain_impact": "collapsed" if is_fragile else "sustained",
            "pattern_types_lost_on_removal": piv["types_lost"],
            "min_patterns_surviving_any_single_removal": survived,
            "sole_support_transactions": sole,
            "candidates_tested": len(candidates),
            "candidates_truncated": capped,
            "is_case_fragile": is_fragile,
        }
        findings = [
            f"Leave-one-out over {len(candidates)} supporting transaction(s){' (truncated to top by amount)' if capped else ''}; "
            f"{len(orig_ids)} patterns in the full case.",
            (f"Most influential transaction: '{pivotal_id}' ({pivotal_tx.amount:,.0f} {pivotal_tx.currency}); removing it "
             f"eliminates pattern type(s) {piv['types_lost'] or 'none'} and leaves {piv['patterns_remaining']} pattern(s)."),
            ("FRAGILE: removing " + ", ".join(sole) + " alone leaves no pattern. The alert rests on a single transaction."
             if is_fragile else
             f"ROBUST: no single transaction is the sole support; at least {survived} independent pattern(s) survive any one removal."),
        ]
        return StressTestResult(
            test_id="ST-005", test_name="pivotal_evidence_sensitivity",
            status="SENSITIVE" if is_fragile else "PASSED",
            description="Leave-one-out diagnostic: does the alert survive the loss of any single supporting transaction?",
            checked_count=len(candidates), passed_count=len(candidates) - len(sole), failed_count=len(sole),
            findings=findings, pivotal_transaction_id=pivotal_id, sensitivity_impact=sensitivity_details)

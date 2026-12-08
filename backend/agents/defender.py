"""
RingTrace: Defender / Alternative-Hypothesis Challenger
Actively queries case data through controlled read-only tools to discover INTRINSIC graph evidence
supporting legitimate business or personal explanations.

Every legitimacy indicator is a falsifiable, computed property of the records. The Defender never
asserts that an account IS a payroll account / merchant -- it reports what the records are
CONSISTENT with and issues Targeted Evidence Acquisition Requests (TEAR) for the documents that
would settle it. It cannot invent facts, jobs, salaries, or customer intent.

Indicators (each True/False, with its evidence):
  recurring_batch      >= 3 identical-amount payments from one payer to >= 3 distinct payees
  commercial_memos     a majority of the payer's batch memos carry commercial keywords
  funding_reconciles   the hub's inflow equals the sum it disbursed (+/-1%): a funded batch
  batch_cadence        the whole batch executes inside a short window (<= 2h)
  operating_retention  an account that both receives and sends keeps > 25% of what it received
"""

from typing import List, Dict, Any, Tuple
import time
from backend.models.schemas import EvidencePack, StructuredClaim, ToolCallRecord, Transaction
from backend.graph.temporal_graph import TemporalTransactionGraph
from backend.evidence.lexicon import commercial_keywords_in


class DefenderAgent:
    """Executes bounded, read-only tools against intrinsic transaction graph evidence."""

    MAX_TOOL_CALLS = 4  # (matches the Planner's tool_budget)

    def __init__(self, evidence_pack: EvidencePack):
        self.evidence_pack = evidence_pack
        self.transactions = evidence_pack.transactions
        self.graph = TemporalTransactionGraph(self.transactions)
        self.tool_call_records: List[ToolCallRecord] = []
        # Populated by execute_read_only_tools(); consumed by the Reconciler.
        self.legitimacy_indicators: Dict[str, Dict[str, Any]] = {}

    # ------------------------------------------------------------------ tools
    def _record(self, name: str, params: Dict[str, Any], matched: List[str], t0: float) -> str:
        if len(self.tool_call_records) >= self.MAX_TOOL_CALLS:
            raise RuntimeError("Defender tool-call budget exceeded")
        tool_id = f"TOOL-CALL-{len(self.tool_call_records) + 1:03d}"
        self.tool_call_records.append(ToolCallRecord(
            tool_id=tool_id, tool_name=name, agent_role="defender", query_params=params,
            matched_record_ids=matched,
            execution_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            timestamp=self.evidence_pack.frozen_at
        ))
        return tool_id

    def execute_read_only_tools(self) -> Tuple[List[StructuredClaim], List[ToolCallRecord]]:
        claims: List[StructuredClaim] = []

        # ---- Tool 1: recurring batch (same payer, same amount, many payees)
        t0 = time.perf_counter()
        clusters = self.graph.detect_amount_clustering(min_count=2)
        batch = next((c for c in clusters
                      if c["anchor_role"] == "payer" and c["frequency"] >= 3 and c["distinct_counterparties"] >= 3), None)
        recurring_pair = next((c for c in clusters
                               if c["distinct_counterparties"] == 1 and c["frequency"] >= 2), None)
        tool1 = self._record("detect_amount_clustering", {"min_occurrences": 2},
                             [t for c in clusters for t in c["transaction_ids"]], t0)
        top = batch or recurring_pair
        self.legitimacy_indicators["recurring_batch"] = {
            "present": batch is not None, "evidence": batch,
        }
        if top:
            is_batch = top is batch
            claims.append(StructuredClaim(
                claim_id="", agent_role="defender", claim_type="recurring_flow",
                statement=(
                    f"Intrinsic Evidence: '{top['anchor_account']}' made {top['frequency']} payments of exactly "
                    f"₹{top['amount']:,.2f} to {top['distinct_counterparties']} distinct "
                    f"payee(s) over {top['span_hours']}h. Consistent with a fixed-rate recurring payment "
                    f"(payroll, EMI, retainer); not proof of one."
                ),
                transaction_ids=top["transaction_ids"][:4], supporting_evidence_ids=[tool1],
                confidence_label="supported" if is_batch else "provisional",
                unknowns=["employer_payroll_register", "employee_employment_contracts"],
                targeted_evidence_requests=[
                    f"Request the payroll/standing-instruction register for Account '{top['anchor_account']}' "
                    f"to substantiate the recurring {top['amount']:,.0f} payments."
                ],
                is_interpretation=True,
            ))

        # ---- Tool 2: commercial memo scan (word-boundary; share of the batch, not any single hit)
        t0 = time.perf_counter()
        memo_hits = [t for t in self.transactions if commercial_keywords_in(t.narrative_memo)]
        tool2 = self._record("scan_commercial_memos", {"match": "word_boundary"},
                             [t.transaction_id for t in memo_hits], t0)
        payer_txs = [t for t in self.transactions if batch and t.source_account == batch["anchor_account"]] \
            if batch else []
        memo_pool = payer_txs or self.transactions
        memo_share = (sum(1 for t in memo_pool if commercial_keywords_in(t.narrative_memo)) / len(memo_pool)
                      if memo_pool else 0.0)
        self.legitimacy_indicators["commercial_memos"] = {
            "present": memo_share >= 0.6, "evidence": {"share": round(memo_share, 2), "hits": len(memo_hits)}}
        if memo_hits:
            first = memo_hits[0]
            claims.append(StructuredClaim(
                claim_id="", agent_role="defender", claim_type="commercial_context",
                statement=(
                    f"Intrinsic Evidence: {len(memo_hits)} of {len(self.transactions)} transaction memos carry "
                    f"commercial keywords {commercial_keywords_in(first.narrative_memo)} "
                    f"(e.g. '{first.narrative_memo}'). Memos are free text and trivially forgeable, so this is "
                    f"weak on its own and must be corroborated."
                ),
                transaction_ids=[t.transaction_id for t in memo_hits[:3]], supporting_evidence_ids=[tool2],
                confidence_label="supported" if memo_share >= 0.6 else "provisional",
                unknowns=["gstin_tax_invoices", "counterparty_commercial_agreements"],
                targeted_evidence_requests=[
                    f"Request the tax invoice behind remittance reference '{first.source_record_id}' "
                    f"to confirm an underlying supply of goods/services."
                ],
                is_interpretation=True,
            ))

        # ---- Tool 3: funding reconciliation, cadence and retention
        t0 = time.perf_counter()
        funded, cadence_ok, operating = False, False, []
        hub = batch["anchor_account"] if batch else None
        if hub:
            node = self.graph.nodes[hub]
            funded = node["total_in"] > 0 and abs(node["total_in"] - node["total_out"]) / node["total_in"] <= 0.01
            times = sorted(self.graph.tx_by_id[t].timestamp for t in node["transactions_out"])
            from backend.graph.temporal_graph import parse_iso
            cadence_ok = (parse_iso(times[-1]) - parse_iso(times[0])).total_seconds() <= 2 * 3600
        for acc in self.evidence_pack.accounts:
            ret = self.graph.compute_account_retention(acc.account_id)
            if ret["classification"] == "operating_capital_retention":
                operating.append(acc.account_id)
        tool3 = self._record("compute_flow_reconciliation", {"retention_threshold": 0.25, "funding_tolerance": 0.01,
                                                             "batch_window_hours": 2},
                             ([hub] if hub else []) + operating, t0)
        self.legitimacy_indicators["funding_reconciles"] = {"present": funded, "evidence": {"hub": hub}}
        self.legitimacy_indicators["batch_cadence"] = {"present": cadence_ok, "evidence": {"hub": hub}}
        self.legitimacy_indicators["operating_retention"] = {"present": bool(operating), "evidence": operating}

        if funded:
            node = self.graph.nodes[hub]
            claims.append(StructuredClaim(
                claim_id="", agent_role="defender", claim_type="funding_reconciliation",
                statement=(
                    f"Intrinsic Evidence: '{hub}' received ₹{node['total_in']:,.2f} and disbursed "
                    f"₹{node['total_out']:,.2f} (within 1%), executing the batch inside "
                    f"{'2h' if cadence_ok else 'a longer window'}. A funded, fully-reconciled batch is "
                    f"consistent with a scheduled disbursement. A mule hub would also pass funds through, "
                    f"so the funding source and purpose must be verified."
                ),
                transaction_ids=[t for t in node["transactions_in"]][:2], supporting_evidence_ids=[tool3],
                confidence_label="provisional",
                unknowns=["funding_source_authorisation"],
                targeted_evidence_requests=[
                    f"Confirm the authorised purpose of the funding inflow into '{hub}' with the originating entity."
                ],
                is_interpretation=True,
            ))

        if operating:
            claims.append(StructuredClaim(
                claim_id="", agent_role="defender", claim_type="retention_dynamics",
                statement=(
                    f"Intrinsic Evidence: Account '{operating[0]}' received and forwarded funds but retained "
                    f">25% of inflow. Inconsistent with a pure pass-through conduit."
                ),
                transaction_ids=[], supporting_evidence_ids=[tool3],
                confidence_label="supported", unknowns=["audited_balance_sheet"],
                targeted_evidence_requests=[
                    f"Request a bank statement / working-capital summary for '{operating[0]}'."
                ],
                is_interpretation=True,
            ))

        # ---- Tool 4: FALSIFICATION of the legitimate-batch hypothesis.
        # Every indicator above describes the hub in isolation, so a mule operator can forge all of
        # them (fixed amounts, 'Salary' memos, exact funding). A real payroll's payees keep or spend
        # the money; they do not immediately forward it onward. If most payees drain >= 70% of their
        # receipt within 24h, the payroll explanation is refuted, not merely weakened.
        if batch:
            t0 = time.perf_counter()
            from backend.graph.temporal_graph import parse_iso
            payees = {self.graph.tx_by_id[t].destination_account: self.graph.tx_by_id[t] for t in batch["transaction_ids"]}
            drained, forwards = [], []
            for acc, tin in payees.items():
                t_in = parse_iso(tin.timestamp)
                fw = [o for o in self.graph.adjacency.get(acc, [])
                      if 0 <= (parse_iso(o.timestamp) - t_in).total_seconds() / 3600.0 <= 24.0]
                if fw and sum(o.amount for o in fw) >= 0.7 * tin.amount:
                    drained.append(acc)
                    forwards.extend(o.transaction_id for o in fw)
            share = len(drained) / len(payees) if payees else 0.0
            refuted = share >= 0.5
            tool4 = self._record("test_payee_retention", {"drain_threshold": 0.7, "window_hours": 24,
                                                          "refutation_share": 0.5}, forwards, t0)
            self.legitimacy_indicators["alternative_refuted"] = {
                "present": refuted, "evidence": {"drained_payees": len(drained), "payees": len(payees), "share": round(share, 2)}}
            if refuted:
                claims.append(StructuredClaim(
                    claim_id="", agent_role="defender", claim_type="alternative_refuted",
                    statement=(
                        f"Falsification result: {len(drained)} of {len(payees)} payees of the recurring batch forwarded "
                        f">=70% of their receipt onward within 24h. Genuine payroll/retainer recipients do not behave "
                        f"this way; the legitimate-batch explanation is REFUTED by the records."
                    ),
                    transaction_ids=forwards[:4], supporting_evidence_ids=[tool4],
                    confidence_label="verified", unknowns=["destination_of_forwarded_funds"],
                    targeted_evidence_requests=[
                        f"Trace the onward beneficiaries of the {len(drained)} forwarding payee accounts."
                    ],
                    is_interpretation=False,
                ))

        # ---- Guardrail: be explicit when nothing exculpatory exists
        if not claims:
            claims.append(StructuredClaim(
                claim_id="", agent_role="defender", claim_type="gap_observation",
                statement=(
                    "Intrinsic audit completed: no payer-anchored recurring amounts, no commercial memos, no funding "
                    "reconciliation and no operating-capital retention found. A legitimate explanation cannot be "
                    "substantiated from transaction data alone."
                ),
                transaction_ids=[], supporting_evidence_ids=[tool1, tool2, tool3],
                confidence_label="verified",
                unknowns=["customer_invoicing_records", "account_purpose", "source_of_wealth"],
                targeted_evidence_requests=[
                    "Issue a Request for Information to originator and intermediary accounts for commercial "
                    "rationale and source-of-wealth documentation."
                ],
                is_interpretation=False,
            ))

        for i, c in enumerate(claims, 1):
            c.claim_id = f"CLM-DEF-{i:03d}"
        return claims, self.tool_call_records

    @property
    def indicator_count(self) -> int:
        """Number of legitimacy indicators standing; zero if the Defender refuted its own hypothesis."""
        if (self.legitimacy_indicators.get("alternative_refuted") or {}).get("present"):
            return 0
        return sum(1 for k, v in self.legitimacy_indicators.items() if k != "alternative_refuted" and v["present"])

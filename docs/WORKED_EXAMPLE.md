# Worked examples: how a case is judged

_Generated from live runs by `scripts/generate_worked_example.py`; `tests/test_docs_current.py` fails if this is stale._
_Data is synthetic. The agents are deterministic and rule-based (no LLM)._

## RT-1042: Circular Mule Ring (Rapid Pass-Through)  (ground-truth label: **suspicious**)

**Recommendation: `ESCALATE_FOR_HUMAN_REVIEW`**  
No legitimacy indicator found in the available records. Verified flow-through structure that survives the loss of any single transaction. Escalated for human determination.

| Stress test | Status | Key finding |
|---|---|---|
| provenance_integrity | PASSED | Validated 4 agent claims against immutable record ledger. |
| temporal_consistency | PASSED | Time consistency verified: no outflow precedes its matching inflow. |
| competing_hypotheses | PASSED | Alternative hypothesis tested: Defender presented 1 counter-claims. |
| contradictions_and_gaps | PASSED | Identified 0 potential contradictory indicators. |
| pivotal_evidence_sensitivity | PASSED | ROBUST: no single transaction is the sole support; at least 1 independent pattern(s) survive any one removal. |

- Patterns detected: cycle_ring, multi_hop_layering, rapid_pass_through
- Verified claims: 3 prosecutor, 1 defender; rejected: 0
- Legitimacy indicators standing: 0

Targeted evidence requests (TEAR):
- Issue a Request for Information to originator and intermediary accounts for commercial rationale and source-of-wealth documentation.

## RT-2091: Corporate Payroll Disbursement (False Positive Challenge)  (ground-truth label: **benign**)

**Recommendation: `CLOSURE_REVIEW`**  
4 independent legitimacy indicators (recurring fixed batch, reconciled funding, cadence, commercial memos) and no cycle/structuring/aggregation structure. Recommend closure review, CONTINGENT on the documents listed under Targeted Evidence Requests.

| Stress test | Status | Key finding |
|---|---|---|
| provenance_integrity | PASSED | Validated 5 agent claims against immutable record ledger. |
| temporal_consistency | PASSED | Time consistency verified: no outflow precedes its matching inflow. |
| competing_hypotheses | PASSED | Alternative hypothesis tested: Defender presented 3 counter-claims. |
| contradictions_and_gaps | CHALLENGED | Hub inflow equals disbursed total (within 1%): a funded, reconciled batch rather than a free-form pass-through. |
| pivotal_evidence_sensitivity | PASSED | ROBUST: no single transaction is the sole support; at least 1 independent pattern(s) survive any one removal. |

- Patterns detected: fan_out_distribution
- Verified claims: 2 prosecutor, 3 defender; rejected: 0
- Legitimacy indicators standing: 4

Targeted evidence requests (TEAR):
- Request the payroll/standing-instruction register for Account 'ACC-PAYROLL-DISBURSE' to substantiate the recurring 45,000 payments.
- Request the tax invoice behind remittance reference 'SRC-REC-2001' to confirm an underlying supply of goods/services.
- Confirm the authorised purpose of the funding inflow into 'ACC-PAYROLL-DISBURSE' with the originating entity.

## RT-3015: Smurfing Fan-In Aggregation  (ground-truth label: **suspicious**)

**Recommendation: `ESCALATE_FOR_HUMAN_REVIEW`**  
No legitimacy indicator found in the available records. Verified flow-through structure that survives the loss of any single transaction. Escalated for human determination.

| Stress test | Status | Key finding |
|---|---|---|
| provenance_integrity | PASSED | Validated 5 agent claims against immutable record ledger. |
| temporal_consistency | PASSED | Time consistency verified: no outflow precedes its matching inflow. |
| competing_hypotheses | PASSED | Alternative hypothesis tested: Defender presented 1 counter-claims. |
| contradictions_and_gaps | PASSED | Identified 0 potential contradictory indicators. |
| pivotal_evidence_sensitivity | PASSED | ROBUST: no single transaction is the sole support; at least 2 independent pattern(s) survive any one removal. |

- Patterns detected: aggregate_pass_through, fan_in_aggregation, structuring
- Verified claims: 4 prosecutor, 1 defender; rejected: 0
- Legitimacy indicators standing: 0

Targeted evidence requests (TEAR):
- Issue a Request for Information to originator and intermediary accounts for commercial rationale and source-of-wealth documentation.

## RT-4088: Planted-Defect Data Integrity Benchmark  (ground-truth label: **defective**)

**Recommendation: `INSUFFICIENT_EVIDENCE`**  
Case contains provenance or chronology anomalies in the source records. Investigation halted before escalation; the data must be audited first.

| Stress test | Status | Key finding |
|---|---|---|
| provenance_integrity | FAILED | Flagged 1 provenance violations. |
| temporal_consistency | FAILED | Detected 1 chronological anomalies in the raw records. |
| competing_hypotheses | PASSED | Alternative hypothesis tested: Defender presented 1 counter-claims. |
| contradictions_and_gaps | PASSED | Identified 0 potential contradictory indicators. |
| pivotal_evidence_sensitivity | PASSED | No patterns detected; sensitivity test not applicable. |

- Patterns detected: none
- Verified claims: 1 prosecutor, 1 defender; rejected: 0
- Legitimacy indicators standing: 0

Targeted evidence requests (TEAR):
- Issue a Request for Information to originator and intermediary accounts for commercial rationale and source-of-wealth documentation.

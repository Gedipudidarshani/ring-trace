# Held-out benchmark v1

_Generated from `results/heldout_v1.json` by `scripts/make_heldout_doc.py`; `tests/test_heldout.py` fails if it is stale._

## Protocol

31 explicit, hand-specified cases (12 suspicious, 15 benign, 4 defective) from AML typologies and ordinary financial behaviour. They were **committed with a SHA-256 (`data/benchmark/heldout_v1.sha256`) before any evaluation code existed** (see git history), run **once**, and every result is published. The runner refuses to run if the file changes. The detectors were **not** modified in response to these results; fixes need a new frozen `heldout_v2`.

**Authorship caveat:** Written and labelled by an AI coding assistant (Claude Code); not reviewed by a human AML analyst. Independence is procedural (frozen before running), not personal, and the same assistant wrote parts of RingTrace.

## Results

| Metric | Detector-only | Prosecutor-only ablation | RingTrace |
|---|---|---|---|
| Overall decision accuracy | 16/31 (52%; 95% CI 35%-68%) | 16/31 (52%; 95% CI 35%-68%) | 22/31 (71%; 95% CI 53%-84%) |
| Suspicious cases escalated | 12/12 (100%; 95% CI 76%-100%) | 12/12 (100%; 95% CI 76%-100%) | 5/12 (42%; 95% CI 19%-68%) |
| Benign cases NOT escalated | 4/15 (27%; 95% CI 11%-52%) | 4/15 (27%; 95% CI 11%-52%) | 13/15 (87%; 95% CI 62%-96%) |
| Corrupt cases withheld | 0/4 (0%; 95% CI 0%-49%) | 0/4 (0%; 95% CI 0%-49%) | 4/4 (100%; 95% CI 51%-100%) |
| Hard-negative subset accuracy | 1/5 (20%; 95% CI 4%-62%) | 1/5 (20%; 95% CI 4%-62%) | 2/5 (40%; 95% CI 12%-77%) |
| Suspicious closed / ignored (lower is better) | 0/12 (0%; 95% CI 0%-24%) | 0/12 (0%; 95% CI 0%-24%) | 0/12 (0%; 95% CI 0%-24%) |

## What this shows

* RingTrace beats the detector-only baseline overall (22/31 vs 16/31) because it stops escalating ordinary behaviour and withholds corrupt records.
* **Its recall of suspicious cases is poor: 5/12.** The in-house suite (written alongside the detectors) reported 81%; the gap between that and this number is the cost of testing on cases you wrote yourself.
* No suspicious case was silently closed (0/12); the misses become `REQUEST_MORE_INFORMATION`, i.e. still surfaced to a human.
* n = 31 gives wide intervals; treat differences of one or two cases as noise.

## RingTrace failures, with diagnosis

| Case | Label | Typology | Got | Why (observation; nothing was changed) |
|---|---|---|---|---|
| HO-S02 | suspicious | funnel account then split | `REQUEST_MORE_INFORMATION` | Only hub topology (fan-in + fan-out) is seen. The exit is split into three transfers (~32% each), so no single outflow matches the aggregate and the aggregate pass-through detector does not fire. |
| HO-S06 | suspicious | slow layering (3 days/hop) | `REQUEST_MORE_INFORMATION` | Detected as a 5-hop chain, but the leave-one-out test finds that removing any one hop collapses the alert, so the 'alert rests on a single transaction' rule downgrades it. |
| HO-S07 | suspicious | quick triangle | `REQUEST_MORE_INFORMATION` | Cycle + pass-through detected; a 3-transaction triangle is inherently fragile, so the same fragility rule downgrades it. |
| HO-S08 | suspicious | many small deposits then exit | `REQUEST_MORE_INFORMATION` | Eight deposits straddle ~40h, outside the 24h aggregate-pass-through window; only fan-in topology is seen. |
| HO-S09 | suspicious | delayed forwarding | `REQUEST_MORE_INFORMATION` | Aggregate pass-through detected, but the minimal 4-transaction structure is fragile under leave-one-out. |
| HO-S10 | suspicious | circular invoicing | `REQUEST_MORE_INFORMATION` | Cycle detected, but one commercial-memo indicator plus fragility downgrades it: invoice-looking memos work as cover. |
| HO-S11 | suspicious | very slow layering (4 days/hop) | `REQUEST_MORE_INFORMATION` | Detected as a chain (the 14-day window does reach it) but fragile under leave-one-out, as S06. |
| HO-B11 | benign | flash-sale merchant (hard negative) | `ESCALATE_FOR_HUMAN_REVIEW` | Collect-from-many then pay-out within hours: identical to smurfing in transaction data alone (documented limitation). |
| HO-B14 | benign | wedding gifts (hard negative) | `ESCALATE_FOR_HUMAN_REVIEW` | Same structure as B11: many small gifts, one large payment the same evening. |

## Implication for v2

The leave-one-out fragility rule conflates *small* with *weak*: a genuine 3-hop structure always collapses when one of its three transactions is removed. A v2 should test a fragility rule that compares against an expected minimum structure, plus split-exit and multi-day aggregation, on **new** frozen cases.

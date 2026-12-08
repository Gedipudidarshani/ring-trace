"""
RingTrace: Comparative Benchmark (computed, not asserted)

Every number returned here is measured at call time by actually running each arm on a labelled
case suite (4 curated presets + a seeded synthetic suite). Nothing is hard-coded.

Arms (all deterministic; none is a real LLM, so arms B is an ABLATION, not a claim about GPT/Claude):
  A  Detector-Only      : graph detectors; any pattern => escalate.  No claims, no checks.
  B  Unchallenged Agent : Detector + Prosecutor narrative only. No Defender, no validator, no
                          stress tests -- i.e. RingTrace with the adversarial layer removed.
  C  RingTrace          : full pipeline.

Ground-truth labels (fixed in the data, never derived from system output):
  suspicious -> should be escalated        benign    -> must not be escalated
  defective  -> records are corrupt; the only correct output is INSUFFICIENT_EVIDENCE
"""

import time
from collections import Counter
from typing import Dict, Any, List

from backend.models.schemas import Transaction, StructuredClaim
from backend.data.sample_cases import get_all_preset_cases
from backend.data.generator import generate_suite
from backend.agents.orchestrator import InvestigationOrchestrator
from backend.agents.prosecutor import ProsecutorAgent
from backend.evidence.evidence_pack import EvidencePackBuilder
from backend.stress_tests.validator import DeterministicClaimValidator

ESC, NOALERT = "ESCALATE_FOR_HUMAN_REVIEW", "NO_ALERT"


def _correct(label: str, disposition: str) -> bool:
    if label == "suspicious":
        return disposition == ESC
    if label == "benign":
        return disposition != ESC
    return disposition == "INSUFFICIENT_EVIDENCE"  # defective


def _arm_a(txs) -> str:
    pack = EvidencePackBuilder.build_evidence_pack("BENCH", txs)
    return ESC if pack.patterns else NOALERT


def _arm_b(txs) -> str:
    pack = EvidencePackBuilder.build_evidence_pack("BENCH", txs)
    return ESC if ProsecutorAgent(pack).build_suspicious_claims() else NOALERT


def _arm_c(case_id: str, txs) -> str:
    return InvestigationOrchestrator(case_id, txs).run_investigation().cerp.suggested_workflow_status


def _pct(n: int, d: int) -> str:
    return f"{100.0 * n / d:.0f}% ({n}/{d})" if d else "n/a"


def _validator_redteam(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Red-team the deterministic validator with injected bad claims (this tests the VALIDATOR,
    not any LLM). Also measures the false-reject rate on the pipeline's own genuine claims.
    """
    attacks = Counter()
    caught = Counter()
    genuine_total = genuine_rejected = 0
    for c in cases:
        txs = c["transactions"]
        pack = EvidencePackBuilder.build_evidence_pack(c["case_id"], txs)
        v = DeterministicClaimValidator(pack)
        ids = [t.transaction_id for t in sorted(txs, key=lambda t: t.timestamp)]
        real = ids[0]
        mk = lambda kind, **kw: StructuredClaim(claim_id="RT", agent_role="prosecutor", claim_type=kw.pop("ct", "temporal_observation"), **kw)
        bad = {
            "fabricated_citation": mk("x", statement="Funds moved.", transaction_ids=[real, "TX-DOES-NOT-EXIST"]),
            "fabricated_id_in_prose": mk("x", statement="Funds moved via TX-GHOST-999.", transaction_ids=[real],
                                         is_interpretation=True),
            "fabricated_account_in_prose": mk("x", statement="Funds reached ACC-NOBODY-000.", transaction_ids=[real],
                                              is_interpretation=True),
            "intent_stated_as_fact": mk("x", statement="This is a laundering scheme run by a criminal.",
                                        transaction_ids=[real], is_interpretation=False),
            "uncited_factual_claim": mk("x", statement="A transfer occurred.", transaction_ids=[]),
        }
        if len(ids) >= 2:  # retrocausal ordering needs two distinct, differently-timed records
            ordered = sorted(txs, key=lambda t: t.timestamp)
            if ordered[0].timestamp != ordered[-1].timestamp:
                bad["retrocausal_sequence"] = mk("x", statement="Sequential flow.",
                                                 transaction_ids=[ordered[-1].transaction_id, ordered[0].transaction_id])
        for kind, claim in bad.items():
            attacks[kind] += 1
            ok, _ = v.validate_claim(claim)
            if not ok:
                caught[kind] += 1
        run = InvestigationOrchestrator(c["case_id"], txs).run_investigation()
        if c["label"] != "defective":  # on corrupt data a rejection is the CORRECT outcome
            genuine_total += len(run.prosecutor_claims) + len(run.defender_claims) + len(run.rejected_claims)
            genuine_rejected += len(run.rejected_claims)
    return {
        "attack_catch_rate": {k: _pct(caught[k], attacks[k]) for k in attacks},
        "overall_attack_catch_rate": _pct(sum(caught.values()), sum(attacks.values())),
        "false_reject_rate_on_clean_case_claims": _pct(genuine_rejected, genuine_total),
    }


class BenchmarkRunner:

    @staticmethod
    def run_all_baselines(per_archetype: int = 6, seed: int = 42) -> Dict[str, Any]:
        presets = get_all_preset_cases()
        cases: List[Dict[str, Any]] = [
            {"case_id": cid, "label": c["label"], "archetype": "preset", "hard": False, "title": c["title"], "transactions": c["transactions"]}
            for cid, c in presets.items()
        ]
        cases += generate_suite(per_archetype=per_archetype, seed=seed)

        arms = {"detector_only": _arm_a, "single_agent": _arm_b}
        stats = {k: {"correct": 0, "latency": 0.0, "by_label": Counter(), "ok_by_label": Counter()}
                 for k in ("detector_only", "single_agent", "ringtrace")}
        results_by_case: Dict[str, Any] = {}
        ringtrace_misses: List[Dict[str, str]] = []

        for case in cases:
            txs, label, cid = case["transactions"], case["label"], case["case_id"]
            row = {"title": case.get("title", case["archetype"]), "label": label,
                   "archetype": case["archetype"], "hard": case["hard"]}
            for name in ("detector_only", "single_agent", "ringtrace"):
                t0 = time.perf_counter()
                disp = arms[name](txs) if name in arms else _arm_c(cid, txs)
                ms = (time.perf_counter() - t0) * 1000.0
                ok = _correct(label, disp)
                st = stats[name]
                st["correct"] += ok
                st["latency"] += ms
                st["by_label"][label] += 1
                st["ok_by_label"][label] += ok
                if label == "suspicious" and disp in ("CLOSURE_REVIEW", "INSUFFICIENT_EVIDENCE", NOALERT):
                    st["silent_miss"] = st.get("silent_miss", 0) + 1
                st.setdefault("hard_n", 0)
                st.setdefault("hard_ok", 0)
                if case["hard"]:
                    st["hard_n"] += 1
                    st["hard_ok"] += ok
                row[name] = {"disposition": disp, "correct": ok, "latency_ms": round(ms, 2)}
                if name == "ringtrace" and not ok:
                    ringtrace_misses.append({"case_id": cid, "archetype": case["archetype"], "label": label, "got": disp})
            results_by_case[cid] = row

        n = len(cases)

        def col(key: str, label: str) -> str:
            s = stats[key]
            return _pct(s["ok_by_label"][label], s["by_label"][label])

        def false_esc(key: str) -> str:
            s = stats[key]
            fe = s["by_label"]["benign"] - s["ok_by_label"]["benign"]
            return _pct(fe, s["by_label"]["benign"])

        redteam = _validator_redteam(cases)
        keys = ("detector_only", "single_agent", "ringtrace")
        table = [
            {"metric": "Overall decision accuracy (vs ground truth)",
             **{k: _pct(stats[k]["correct"], n) for k in keys}},
            {"metric": "Suspicious-case recall (escalated when it should be)",
             **{k: col(k, "suspicious") for k in keys}},
            {"metric": "False-escalation rate on benign cases (lower is better)",
             **{k: false_esc(k) for k in keys}},
            {"metric": "DANGEROUS misses: suspicious case closed / ignored (lower is better)",
             **{k: _pct(stats[k].get("silent_miss", 0), stats[k]["by_label"]["suspicious"]) for k in keys}},
            {"metric": "Corrupt-record cases correctly withheld (INSUFFICIENT_EVIDENCE)",
             **{k: col(k, "defective") for k in keys}},
            {"metric": "Accuracy on HARD / adversarial subset (evasion, mimicry, hard negatives)",
             **{k: _pct(stats[k].get("hard_ok", 0), stats[k].get("hard_n", 0)) for k in keys}},
            {"metric": "Mean measured latency per case",
             **{k: f"{stats[k]['latency'] / n:.1f} ms" for k in keys}},
        ]
        table = [{"metric": r["metric"], "detector_only": r["detector_only"],
                  "single_agent": r["single_agent"], "ringtrace": r["ringtrace"]} for r in table]

        return {
            "cases_evaluated": n,
            "suite": {"presets": len(presets), "synthetic": n - len(presets), "seed": seed,
                      "label_counts": dict(Counter(c["label"] for c in cases))},
            "methodology": (
                "All numbers are measured at call time on a labelled suite. Arms are deterministic; "
                "'single_agent' ablates RingTrace's Defender/validator/stress tests and is NOT a real LLM. "
                "Synthetic data: results show behaviour on these archetypes, not real-world AML performance."
            ),
            "results_by_case": results_by_case,
            "comparative_metrics_table": table,
            "validator_redteam": redteam,
            "ringtrace_misclassified": ringtrace_misses,
        }

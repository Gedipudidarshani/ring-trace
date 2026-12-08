"""
Measure how a REAL model behaves behind the validator: how many of its claims survive, and why the rest are rejected.

    ANTHROPIC_API_KEY=... python scripts/llm_claim_audit.py        # writes results/llm_claim_audit.json

Refuses to run without a key (nothing is simulated). Never run by CI. Reported figures are about the model's
*claim quality*, not about the correctness of RingTrace's recommendations (which the model cannot influence).
"""
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 1.0]
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def main() -> int:
    from backend.agents.orchestrator import InvestigationOrchestrator
    from backend.data.sample_cases import get_all_preset_cases
    from backend.llm.client import AnthropicClient
    from backend.models.schemas import Transaction
    try:
        client = AnthropicClient()
    except RuntimeError as exc:
        print(f"REFUSING TO RUN: {exc}", file=sys.stderr)
        return 2
    cases = [(cid, c["transactions"]) for cid, c in get_all_preset_cases().items()]
    held = json.loads((ROOT / "data" / "benchmark" / "heldout_v1.json").read_text(encoding="utf-8"))["cases"]
    cases += [(c["case_id"], [Transaction(**t) for t in c["transactions"]]) for c in held]
    proposed = accepted = failed = 0
    reasons: Counter = Counter()
    for cid, txs in cases:
        res = InvestigationOrchestrator(cid, txs, llm_client=client).run_investigation()
        if res.llm_status != "ok":
            failed += 1
            continue
        accepted += len(res.llm_claims)
        proposed += len(res.llm_claims) + len(res.llm_rejected_claims)
        for c in res.llm_rejected_claims:
            reasons[(c.rejection_reason or "").split(":")[1].strip()[:60] if ":" in (c.rejection_reason or "") else "other"] += 1
    out = {"model": client.model, "cases": len(cases), "cases_where_model_call_failed": failed,
           "claims_proposed": proposed, "claims_accepted": accepted,
           "acceptance_rate": {"k": accepted, "n": proposed, "ci95": wilson(accepted, proposed)},
           "rejection_reasons": dict(reasons.most_common()),
           "note": "about the model's claim quality only; recommendations are deterministic and unaffected"}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "llm_claim_audit.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

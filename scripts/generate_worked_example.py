"""Regenerate docs/WORKED_EXAMPLE.md from real investigation runs:  python scripts/generate_worked_example.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def render() -> str:
    from backend.agents.orchestrator import InvestigationOrchestrator
    from backend.data.sample_cases import get_all_preset_cases

    out = ["# Worked examples: how a case is judged", "",
           "_Generated from live runs by `scripts/generate_worked_example.py`; `tests/test_docs_current.py` fails if this is stale._",
           "_Data is synthetic. The agents are deterministic and rule-based (no LLM)._", ""]
    for cid, case in get_all_preset_cases().items():
        r = InvestigationOrchestrator(cid, case["transactions"]).run_investigation()
        out += [f"## {cid}: {case['title']}  (ground-truth label: **{case['label']}**)", "",
                f"**Recommendation: `{r.cerp.suggested_workflow_status}`**  \n{r.cerp.workflow_explanation}", "",
                "| Stress test | Status | Key finding |", "|---|---|---|"]
        for t in r.stress_test_results:
            finding = (t.findings[-1] if t.findings else "").replace("|", "/")
            out.append(f"| {t.test_name} | {t.status} | {finding} |")
        pats = sorted({p.pattern_type for p in r.evidence_pack.patterns}) or ["none"]
        out += ["", f"- Patterns detected: {', '.join(pats)}",
                f"- Verified claims: {len(r.prosecutor_claims)} prosecutor, {len(r.defender_claims)} defender; "
                f"rejected: {len(r.rejected_claims)}",
                f"- Legitimacy indicators standing: {r.reconciler_summary.get('legitimacy_indicator_count', 0)}", ""]
        if r.cerp.targeted_evidence_requests:
            out += ["Targeted evidence requests (TEAR):"] + [f"- {x}" for x in r.cerp.targeted_evidence_requests[:3]] + [""]
    return "\n".join(out)


if __name__ == "__main__":
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "WORKED_EXAMPLE.md").write_text(render(), encoding="utf-8")
    print("wrote docs/WORKED_EXAMPLE.md")

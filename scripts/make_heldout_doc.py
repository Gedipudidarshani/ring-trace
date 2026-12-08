"""Regenerate docs/HELDOUT_V1.md from results/heldout_v1.json:  python scripts/make_heldout_doc.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Human diagnosis of each v1 failure. Observations only: NOTHING was changed in the detectors in response (that would
# invalidate v1). Fixes belong in a new frozen set, heldout_v2.
DIAGNOSIS = {
    "HO-S02": "Only hub topology (fan-in + fan-out) is seen. The exit is split into three transfers (~32% each), so no single outflow matches the aggregate and the aggregate pass-through detector does not fire.",
    "HO-S06": "Detected as a 5-hop chain, but the leave-one-out test finds that removing any one hop collapses the alert, so the 'alert rests on a single transaction' rule downgrades it.",
    "HO-S07": "Cycle + pass-through detected; a 3-transaction triangle is inherently fragile, so the same fragility rule downgrades it.",
    "HO-S08": "Eight deposits straddle ~40h, outside the 24h aggregate-pass-through window; only fan-in topology is seen.",
    "HO-S09": "Aggregate pass-through detected, but the minimal 4-transaction structure is fragile under leave-one-out.",
    "HO-S10": "Cycle detected, but one commercial-memo indicator plus fragility downgrades it: invoice-looking memos work as cover.",
    "HO-S11": "Detected as a chain (the 14-day window does reach it) but fragile under leave-one-out, as S06.",
    "HO-B11": "Collect-from-many then pay-out within hours: identical to smurfing in transaction data alone (documented limitation).",
    "HO-B14": "Same structure as B11: many small gifts, one large payment the same evening.",
}


def pct(c):
    return f"{c['correct']}/{c['n']} ({c['rate']:.0%}; 95% CI {c['ci95'][0]:.0%}-{c['ci95'][1]:.0%})"


def render() -> str:
    r = json.loads((ROOT / "results" / "heldout_v1.json").read_text(encoding="utf-8"))
    s = r["summary"]
    arms = [("detector_only", "Detector-only"), ("prosecutor_only_ablation", "Prosecutor-only ablation"), ("ringtrace", "RingTrace")]
    lines = [
        "# Held-out benchmark v1", "",
        "_Generated from `results/heldout_v1.json` by `scripts/make_heldout_doc.py`; `tests/test_heldout.py` fails if it is stale._", "",
        "## Protocol", "",
        f"{r['n_cases']} explicit, hand-specified cases ({r['label_counts']['suspicious']} suspicious, {r['label_counts']['benign']} benign, "
        f"{r['label_counts']['defective']} defective) from AML typologies and ordinary financial behaviour. They were **committed with a SHA-256 "
        "(`data/benchmark/heldout_v1.sha256`) before any evaluation code existed** (see git history), run **once**, and every result is "
        "published. The runner refuses to run if the file changes. The detectors were **not** modified in response to these results; fixes need "
        "a new frozen `heldout_v2`.", "",
        f"**Authorship caveat:** {r['authorship']} Independence is procedural (frozen before running), not personal, and the same "
        "assistant wrote parts of RingTrace.", "",
        "## Results", "",
        "| Metric | " + " | ".join(n for _, n in arms) + " |", "|---|" + "---|" * len(arms),
    ]
    for key, label in [("overall_accuracy", "Overall decision accuracy"), ("suspicious_recall", "Suspicious cases escalated"),
                       ("benign_not_escalated", "Benign cases NOT escalated"), ("defective_withheld", "Corrupt cases withheld"),
                       ("hard_subset_accuracy", "Hard-negative subset accuracy"), ("dangerous_misses", "Suspicious closed / ignored (lower is better)")]:
        lines.append(f"| {label} | " + " | ".join(pct(s[a][key]) for a, _ in arms) + " |")
    lines += ["", "## What this shows", "",
              f"* RingTrace beats the detector-only baseline overall ({s['ringtrace']['overall_accuracy']['correct']}/{r['n_cases']} vs "
              f"{s['detector_only']['overall_accuracy']['correct']}/{r['n_cases']}) because it stops escalating ordinary behaviour and withholds corrupt records.",
              f"* **Its recall of suspicious cases is poor: {s['ringtrace']['suspicious_recall']['correct']}/{s['ringtrace']['suspicious_recall']['n']}.** "
              "The in-house suite (written alongside the detectors) reported 81%; the gap between that and this number is the cost of testing on "
              "cases you wrote yourself.",
              f"* No suspicious case was silently closed ({s['ringtrace']['dangerous_misses']['correct']}/{s['ringtrace']['dangerous_misses']['n']}); the misses become "
              "`REQUEST_MORE_INFORMATION`, i.e. still surfaced to a human.",
              "* n = 31 gives wide intervals; treat differences of one or two cases as noise.", "",
              "## RingTrace failures, with diagnosis", "",
              "| Case | Label | Typology | Got | Why (observation; nothing was changed) |", "|---|---|---|---|---|"]
    for f in r["ringtrace_failures"]:
        lines.append(f"| {f['case_id']} | {f['label']} | {f['typology']} | `{f['got']}` | {DIAGNOSIS.get(f['case_id'], 'not diagnosed')} |")
    lines += ["", "## Implication for v2", "",
              "The leave-one-out fragility rule conflates *small* with *weak*: a genuine 3-hop structure always collapses when one of its three "
              "transactions is removed. A v2 should test a fragility rule that compares against an expected minimum structure, plus "
              "split-exit and multi-day aggregation, on **new** frozen cases."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "HELDOUT_V1.md").write_text(render(), encoding="utf-8")
    print("wrote docs/HELDOUT_V1.md")

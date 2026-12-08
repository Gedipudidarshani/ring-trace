"""
Run the frozen held-out benchmark once and publish every result, including failures.

    python scripts/run_heldout.py --version v1        # writes results/heldout_v1.json

Refuses to run if the case file's SHA-256 no longer matches the frozen manifest (i.e. someone edited the cases).
Arms (all deterministic, none is an LLM): detector-only, prosecutor-only ablation, full RingTrace.
"""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.evaluation.benchmark import _arm_a, _arm_b, _arm_c, _correct  # noqa: E402
from backend.models.schemas import Transaction  # noqa: E402


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def cell(k: int, n: int):
    return {"correct": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def canonical_sha256(path: Path) -> str:
    """SHA-256 over LF-normalised bytes, so the freeze does not depend on the platform's line endings (git may check files
    out with CRLF on Windows)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verify_frozen(version: str, data_dir: Path) -> bytes:
    data = (data_dir / f"heldout_{version}.json").read_bytes()
    expected = (data_dir / f"heldout_{version}.sha256").read_text().split()[0]
    actual = canonical_sha256(data_dir / f"heldout_{version}.json")
    if actual != expected:
        sys.exit(f"REFUSING TO RUN: heldout_{version}.json does not match its frozen SHA-256.\n"
                 f"  frozen {expected}\n  actual {actual}\nWrite a new version instead of editing a frozen one.")
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="v1")
    ap.add_argument("--out", default=None)
    ap.add_argument("--data-dir", default=str(ROOT / "data" / "benchmark"))
    args = ap.parse_args()
    data_dir = Path(args.data_dir)
    doc = json.loads(verify_frozen(args.version, data_dir))
    arms = {"detector_only": _arm_a, "prosecutor_only_ablation": _arm_b, "ringtrace": None}
    per_case, tallies = [], {a: Counter() for a in arms}
    for case in doc["cases"]:
        txs = [Transaction(**t) for t in case["transactions"]]
        row = {"case_id": case["case_id"], "label": case["label"], "typology": case["typology"], "hard": case["hard"]}
        for arm, fn in arms.items():
            disp = fn(txs) if fn else _arm_c(case["case_id"], txs)
            ok = _correct(case["label"], disp)
            row[arm] = {"disposition": disp, "correct": ok}
            tallies[arm]["all"] += ok
            tallies[arm][f"{case['label']}_n"] += 1
            tallies[arm][f"{case['label']}_ok"] += ok
            if case["label"] == "suspicious" and disp in ("CLOSURE_REVIEW", "INSUFFICIENT_EVIDENCE", "NO_ALERT"):
                tallies[arm]["dangerous"] += 1
            if case["hard"]:
                tallies[arm]["hard_n"] += 1
                tallies[arm]["hard_ok"] += ok
        per_case.append(row)

    n = len(doc["cases"])
    summary = {}
    for arm, t in tallies.items():
        summary[arm] = {
            "overall_accuracy": cell(t["all"], n),
            "suspicious_recall": cell(t["suspicious_ok"], t["suspicious_n"]),
            "benign_not_escalated": cell(t["benign_ok"], t["benign_n"]),
            "defective_withheld": cell(t["defective_ok"], t["defective_n"]),
            "hard_subset_accuracy": cell(t["hard_ok"], t["hard_n"]),
            "dangerous_misses": cell(t["dangerous"], t["suspicious_n"]),
        }
    result = {
        "version": args.version, "frozen_sha256": canonical_sha256(data_dir / f"heldout_{args.version}.json"),
        "n_cases": n, "label_counts": dict(Counter(c["label"] for c in doc["cases"])),
        "authorship": doc["authorship"], "summary": summary, "per_case": per_case,
        "ringtrace_failures": [{"case_id": r["case_id"], "typology": r["typology"], "label": r["label"],
                                "got": r["ringtrace"]["disposition"]} for r in per_case if not r["ringtrace"]["correct"]],
    }
    out = Path(args.out or ROOT / "results" / f"heldout_{args.version}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"held-out {args.version}: {n} cases")
    for arm, s in summary.items():
        print(f"  {arm:26s} overall {s['overall_accuracy']['correct']}/{n}  recall {s['suspicious_recall']['correct']}/{s['suspicious_recall']['n']}  "
              f"benign-ok {s['benign_not_escalated']['correct']}/{s['benign_not_escalated']['n']}  "
              f"defective-ok {s['defective_withheld']['correct']}/{s['defective_withheld']['n']}  dangerous {s['dangerous_misses']['correct']}")
    print("RingTrace failures:")
    for f in result["ringtrace_failures"]:
        print(f"  {f['case_id']:8s} [{f['label']:10s}] {f['typology']}  -> {f['got']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

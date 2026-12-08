"""The held-out benchmark must stay frozen, reproducible, and honestly reported."""
import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
BENCH = ROOT / "data" / "benchmark"


class TestHeldout(unittest.TestCase):
    def test_cases_match_the_frozen_hash(self):
        from run_heldout import canonical_sha256
        expected = (BENCH / "heldout_v1.sha256").read_text().split()[0]
        self.assertEqual(canonical_sha256(BENCH / "heldout_v1.json"), expected,
                         "heldout_v1.json was edited after freezing; write heldout_v2 instead")

    def test_case_file_is_well_formed(self):
        doc = json.loads((BENCH / "heldout_v1.json").read_text(encoding="utf-8"))
        ids = [c["case_id"] for c in doc["cases"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(Counter(c["label"] for c in doc["cases"]), {"suspicious": 12, "benign": 15, "defective": 4})
        self.assertIn("AI coding assistant", doc["authorship"])
        for c in doc["cases"]:
            self.assertTrue(c["rationale"] and c["transactions"])

    def test_it_was_not_built_with_the_in_repo_generator(self):
        src = (BENCH / "build_heldout_v1.py").read_text(encoding="utf-8")
        self.assertNotIn("backend.data.generator", src)
        self.assertNotIn("import random", src)

    def test_runner_refuses_a_tampered_case_file(self):
        tmp = ROOT / "tests" / "_tmp_heldout"
        tmp.mkdir(exist_ok=True)
        try:
            shutil.copy(BENCH / "heldout_v1.json", tmp / "heldout_v1.json")
            shutil.copy(BENCH / "heldout_v1.sha256", tmp / "heldout_v1.sha256")
            doc = json.loads((tmp / "heldout_v1.json").read_text(encoding="utf-8"))
            doc["cases"][0]["label"] = "benign"                       # quietly relabel a case
            (tmp / "heldout_v1.json").write_text(json.dumps(doc), encoding="utf-8")
            r = subprocess.run([sys.executable, "scripts/run_heldout.py", "--data-dir", str(tmp), "--out", str(tmp / "o.json")],
                               cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("REFUSING TO RUN", r.stderr + r.stdout)
            self.assertFalse((tmp / "o.json").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_published_results_are_exactly_what_the_code_produces(self):
        from run_heldout import verify_frozen  # noqa: F401  (import check)
        committed = json.loads((ROOT / "results" / "heldout_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(committed["frozen_sha256"], (BENCH / "heldout_v1.sha256").read_text().split()[0])
        out = ROOT / "tests" / "_tmp_rerun.json"
        try:
            subprocess.run([sys.executable, "scripts/run_heldout.py", "--out", str(out)], cwd=ROOT, check=True, capture_output=True)
            fresh = json.loads(out.read_text(encoding="utf-8"))
        finally:
            out.unlink(missing_ok=True)
        self.assertEqual(committed["summary"], fresh["summary"])
        self.assertEqual(committed["per_case"], fresh["per_case"])

    def test_failures_are_published_not_hidden(self):
        r = json.loads((ROOT / "results" / "heldout_v1.json").read_text(encoding="utf-8"))
        self.assertTrue(r["ringtrace_failures"])
        self.assertEqual(len(r["ringtrace_failures"]),
                         sum(1 for c in r["per_case"] if not c["ringtrace"]["correct"]))

    def test_no_suspicious_case_is_silently_closed(self):
        r = json.loads((ROOT / "results" / "heldout_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(r["summary"]["ringtrace"]["dangerous_misses"]["correct"], 0)

    def test_generated_doc_is_current(self):
        from make_heldout_doc import DIAGNOSIS, render
        committed = (ROOT / "docs" / "HELDOUT_V1.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(committed.strip(), render().strip(), "run python scripts/make_heldout_doc.py")
        r = json.loads((ROOT / "results" / "heldout_v1.json").read_text(encoding="utf-8"))
        self.assertEqual({f["case_id"] for f in r["ringtrace_failures"]}, set(DIAGNOSIS),
                         "every failure needs a diagnosis, and no stale diagnosis may remain")

    def test_readme_quotes_the_published_numbers(self):
        r = json.loads((ROOT / "results" / "heldout_v1.json").read_text(encoding="utf-8"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        rt, det = r["summary"]["ringtrace"], r["summary"]["detector_only"]
        for cell in (rt["overall_accuracy"], rt["suspicious_recall"], rt["benign_not_escalated"], rt["defective_withheld"],
                     det["overall_accuracy"], det["benign_not_escalated"]):
            self.assertIn(f"{cell['correct']}/{cell['n']}", readme)
        self.assertIn(f"{round(rt['suspicious_recall']['rate'] * 100)}%", readme)


if __name__ == "__main__":
    unittest.main()

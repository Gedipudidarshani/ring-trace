"""docs/WORKED_EXAMPLE.md must be exactly what the code produces today."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


class TestDocsCurrent(unittest.TestCase):
    def test_worked_example_is_current_and_deterministic(self):
        from generate_worked_example import render
        first, second = render(), render()
        self.assertEqual(first, second, "generator is not deterministic")
        committed = (ROOT / "docs" / "WORKED_EXAMPLE.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(committed.strip(), first.strip(),
                         "docs/WORKED_EXAMPLE.md is stale: run python scripts/generate_worked_example.py")


if __name__ == "__main__":
    unittest.main()

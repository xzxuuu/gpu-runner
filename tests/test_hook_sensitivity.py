from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from export_hook_sensitivity import EXPECTED_RAW, raw_frontier  # noqa: E402


class HookSensitivityTests(unittest.TestCase):
    def test_raw_frontiers_are_exact_and_distinct(self) -> None:
        for branch, expected in EXPECTED_RAW.items():
            bags = raw_frontier(branch)
            self.assertEqual(len(bags), expected)
            for words in bags:
                self.assertEqual(len(words), 12)
                self.assertEqual(len(set(words)), 12)
                self.assertTrue({"dutch", "fog", "parrot", "fiber", "fork"} <= set(words))
                if branch in {"finish", "win"}:
                    self.assertTrue({"winter", branch} <= set(words))
                else:
                    self.assertIn("possible", words)
                    self.assertNotIn("winter", words)


if __name__ == "__main__":
    unittest.main()

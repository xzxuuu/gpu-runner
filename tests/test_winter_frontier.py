from __future__ import annotations

import unittest

from scripts.export_winter_frontier import frontier


class WinterFrontierTests(unittest.TestCase):
    def test_frontier_is_source_balanced_novel_and_deterministic(self) -> None:
        bags, report = frontier()
        self.assertEqual(report["raw_unique_sets"], 56_550)
        self.assertEqual(report["prior_overlap"], 26_843)
        self.assertEqual(report["novel_sets"], 29_707)
        self.assertEqual(len(bags), 29_707)
        self.assertEqual(bags, sorted(set(bags)))
        for words in bags:
            self.assertEqual(len(words), 12)
            self.assertEqual(len(set(words)), 12)
            self.assertTrue({"dutch", "fog", "parrot", "fiber", "fork", "winter"} <= set(words))


if __name__ == "__main__":
    unittest.main()

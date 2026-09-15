from __future__ import annotations

import json
import unittest
from pathlib import Path

from common import ROOT, WORDLIST_PATH

from puzzlegpu.model import Manifest


class WinterFrontierTests(unittest.TestCase):
    def test_frontier_is_source_balanced_novel_and_deterministic(self) -> None:
        job = Path(ROOT) / "plans" / "winter-frontier"
        report = json.loads((job / "export-report.json").read_text())
        manifest = Manifest.load(job / "manifest.json", WORDLIST_PATH)
        self.assertEqual(report["manifest_id"], manifest.manifest_id)
        self.assertEqual(report["raw_unique_sets"], 56_550)
        self.assertEqual(report["prior_overlap"], 26_843)
        self.assertEqual(report["novel_sets"], 29_707)
        self.assertEqual(len(manifest.tasks), 29_707)
        bags = [task.words for task in manifest.tasks]
        self.assertEqual(bags, sorted(set(bags)))
        for words in bags:
            self.assertEqual(len(words), 12)
            self.assertEqual(len(set(words)), 12)
            self.assertTrue(
                {"dutch", "fog", "parrot", "fiber", "fork", "winter"} <= set(words)
            )


if __name__ == "__main__":
    unittest.main()

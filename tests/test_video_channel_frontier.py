from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from export_video_channel_frontier import (  # noqa: E402
    EXPECTED_RAW,
    SPOKEN,
    VISUAL,
    completed_multisets,
    frontier,
    raw_frontier,
)


class VideoChannelFrontierTests(unittest.TestCase):
    def test_branches_are_exact_and_disjoint(self) -> None:
        branches = {name: raw_frontier(name) for name in EXPECTED_RAW}
        for name, rows in branches.items():
            self.assertEqual(len(rows), EXPECTED_RAW[name])
            for words in rows:
                selected_visual = len(set(words) & set(VISUAL))
                selected_spoken = len(set(words) & set(SPOKEN))
                expected_visual = {"visual-two": 2, "visual-spoken": 1, "visual-one": 1}.get(name, 0)
                expected_spoken = {"visual-spoken": 1, "spoken-one": 1, "spoken-two": 2}.get(name, 0)
                self.assertEqual(selected_visual, expected_visual)
                self.assertEqual(selected_spoken, expected_spoken)
                self.assertTrue({"dutch", "fog", "parrot", "fiber", "fork"} <= set(words))
        names = list(branches)
        for left_index, left in enumerate(names):
            for right in names[left_index + 1:]:
                self.assertFalse(branches[left] & branches[right])

    def test_spoken_frontiers_subtract_every_completed_multiset(self) -> None:
        prior, sources = completed_multisets()
        source_paths = {source["path"] for source in sources}
        for branch in ("visual-spoken", "visual-two", "visual-one"):
            self.assertIn(f"gpu-runner/plans/video-channel-{branch}/manifest.json", source_paths)

        expectations = {
            "spoken-two": (0, 4_320),
            "spoken-one": (6_232, 13_928),
        }
        for branch, (expected_overlap, expected_novel) in expectations.items():
            novel, coverage = frontier(branch)
            self.assertEqual(coverage["prior_overlap"], expected_overlap)
            self.assertEqual(len(novel), expected_novel)
            self.assertFalse(set(novel) & prior)


if __name__ == "__main__":
    unittest.main()

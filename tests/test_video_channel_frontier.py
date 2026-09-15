from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from export_video_channel_frontier import EXPECTED_RAW, SPOKEN, VISUAL, raw_frontier  # noqa: E402


class VideoChannelFrontierTests(unittest.TestCase):
    def test_branches_are_exact_and_disjoint(self) -> None:
        branches = {name: raw_frontier(name) for name in EXPECTED_RAW}
        for name, rows in branches.items():
            self.assertEqual(len(rows), EXPECTED_RAW[name])
            for words in rows:
                selected_visual = len(set(words) & set(VISUAL))
                selected_spoken = len(set(words) & set(SPOKEN))
                self.assertEqual(selected_visual, 2 if name == "visual-two" else 1)
                self.assertEqual(selected_spoken, 1 if name == "visual-spoken" else 0)
                self.assertTrue({"dutch", "fog", "parrot", "fiber", "fork"} <= set(words))
        names = list(branches)
        for left_index, left in enumerate(names):
            for right in names[left_index + 1:]:
                self.assertFalse(branches[left] & branches[right])


if __name__ == "__main__":
    unittest.main()

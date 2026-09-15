from __future__ import annotations

import json
import unittest
from collections import Counter

from common import ROOT, WORDLIST_PATH

from puzzlegpu.cli import load_shards
from puzzlegpu.model import Manifest

MANIFEST_PATH = ROOT / "plans/g5-repeated-there/manifest.json"
REPORT_PATH = ROOT / "plans/g5-repeated-there/export-report.json"


class G5RepeatedThereTests(unittest.TestCase):
    def test_artifact_is_exact_and_disjoint(self) -> None:
        manifest = Manifest.load(MANIFEST_PATH, WORDLIST_PATH)
        shards = load_shards(MANIFEST_PATH.parent / "plan", manifest)
        report = json.loads(REPORT_PATH.read_text())

        self.assertEqual(manifest.manifest_id, "manifest_ef82a0b8d4bec1b958c7d146")
        self.assertEqual(len(manifest.tasks), 7_920)
        self.assertEqual(report["raw_repeat_sets"], 7_920)
        self.assertEqual(report["novel_sets"], 7_920)
        self.assertEqual(report["prior_overlap"], 0)
        self.assertEqual(
            report["candidate_multisets_sha256"],
            "4dd3cb4ce9ce5299a37b65ab2b14b8d17c957a5b840742e5475800a0dbe65062",
        )
        self.assertEqual(len(shards), 15)
        self.assertEqual(sum(shard.expected_orders for shard in shards), 1_437_004_800)
        self.assertEqual(manifest.expected_orders, 1_437_004_800)

        bags = [tuple(sorted(task.words)) for task in manifest.tasks]
        self.assertEqual(len(bags), len(set(bags)))
        for task in manifest.tasks:
            counts = Counter(task.words)
            self.assertEqual(counts["there"], 2)
            self.assertTrue(
                all(count == 1 for word, count in counts.items() if word != "there")
            )
            self.assertEqual(task.anchors, {1: "dutch", 5: "fog", 12: "parrot"})
            self.assertLessEqual(
                {"dutch", "fiber", "fork", "fog", "parrot"}, set(task.words)
            )

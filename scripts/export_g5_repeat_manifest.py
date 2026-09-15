#!/usr/bin/env python3
"""Export the repeated-``there`` neighbor of corrected G5; never search it."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESEARCH_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))

from export_g5_manifest import (
    BLOG_PROSE,
    CORE,
    VIDEO_CARRIERS,
    completed_multisets,
    sha256_file,
)
from export_literal_manifest import TARGET

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

EXPECTED_RAW_SETS = 7_920
COMPLETED_G5 = "plans/g5-repaired/manifest.json"


def repeated_there_multisets() -> tuple[list[tuple[str, ...]], dict[str, object]]:
    """Return novel bags with one blog and one video occurrence of ``there``."""
    video_without_there = tuple(word for word in VIDEO_CARRIERS if word != "there")
    raw = {
        tuple(sorted(CORE + prose + ("there", "there") + video_extra))
        for prose in itertools.combinations(BLOG_PROSE, 2)
        for video_extra in itertools.combinations(video_without_there, 3)
    }
    if len(raw) != EXPECTED_RAW_SETS:
        raise ValueError(f"unexpected repeated-there G5 universe: {len(raw)}")
    if any(words.count("there") != 2 or len(words) != 12 for words in raw):
        raise ValueError("repeated-there universe violates the occurrence contract")

    prior, sources = completed_multisets()
    completed_path = ROOT / COMPLETED_G5
    completed_raw = json.loads(completed_path.read_text())
    prior.update(tuple(sorted(task["words"])) for task in completed_raw["tasks"])
    sources.append({
        "path": f"gpu-runner/{COMPLETED_G5}",
        "sha256": sha256_file(completed_path),
        "rows": len(completed_raw["tasks"]),
        "contract_eligible_rows": len(completed_raw["tasks"]),
        "manifest_id": completed_raw["manifest_id"],
    })
    ordered = sorted(raw)
    novel = [words for words in ordered if words not in prior]
    return novel, {
        "raw_repeat_sets": len(ordered),
        "prior_overlap": len(ordered) - len(novel),
        "novel_sets": len(novel),
        "prior_sources": sources,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-orders", type=int, default=100_000_000)
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new directory")
    if args.target_orders <= 0:
        parser.error("target-orders must be positive")

    wordlist_path = ROOT / "assets/bip39-english.txt"
    wordlist = set(load_wordlist(wordlist_path))
    vocabulary = set(CORE + BLOG_PROSE + VIDEO_CARRIERS)
    if not vocabulary <= wordlist:
        raise ValueError(f"non-BIP39 G5 repeat vocabulary: {sorted(vocabulary - wordlist)}")
    bags, coverage = repeated_there_multisets()
    normalized_path = RESEARCH_ROOT / "new/analysis/normalized-search-evidence.json"
    normalized = json.loads(normalized_path.read_text())
    tasks = [{
        "family": "g5-repeated-there-frontier",
        "label": " ".join(words),
        "words": list(words),
        "anchors": {"1": "dutch", "5": "fog", "12": "parrot"},
        "forbidden_positions": {},
    } for words in bags]
    raw = build_manifest(
        target_address=TARGET,
        tasks=tasks,
        wordlist_path=wordlist_path,
        metadata={
            "model": "g5-repeated-there-frontier",
            "required_words": [*CORE, "there", "there"],
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "source_split": [6, 6],
            "blog_selection": "dutch/fiber/fork plus 2 of 9 prose words plus blog there",
            "video_selection": "fog/parrot plus video there plus 3 of 12 other carriers",
            "repeat_policy": "there selected once from each source; equal occurrences canonically deduplicated",
            "prior_coverage": coverage,
            "normalized_evidence": {
                "path": "new/analysis/normalized-search-evidence.json",
                "registry_id": normalized["registry_id"],
                "sha256": sha256_file(normalized_path),
            },
        },
    )
    manifest_path = args.output / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, wordlist_path)
    validate_cuda_manifest(manifest)
    if manifest.expected_orders != len(bags) * 181_440:
        raise ValueError("unexpected repeated-there G5 anchored order count")
    command_plan(argparse.Namespace(
        manifest=manifest_path,
        wordlist=wordlist_path,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report = {
        "status": "prepared_not_searched",
        "branch": "g5-repeated-there",
        "manifest_id": manifest.manifest_id,
        "tasks": len(bags),
        "expected_orders": manifest.expected_orders,
        "candidate_multisets_sha256": hashlib.sha256(
            json.dumps(bags, separators=(",", ":")).encode()
        ).hexdigest(),
        **coverage,
    }
    if args.bundle:
        report["bundle"] = create_bundle(
            manifest_path, args.output / "plan", wordlist_path,
            args.output / "job.puzzlegpu.zip",
        )
    write_json(args.output / "export-report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

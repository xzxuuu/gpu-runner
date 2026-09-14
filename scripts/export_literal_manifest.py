#!/usr/bin/env python3
"""Export the explicit literal 6+6 model; never execute a wallet search.

The assurance-addition branch requires `also`, so it is disjoint from base.
Historical coverage is deliberately not subtracted without compatible evidence.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

BLOG = (
    "Round dutch cattle is living in the forest and eating wood. "
    "Only because there is a lot of healthy fiber. Hunter like the rib roast dinner fresh."
)
VIDEO = (
    "Don't expect anything easy there will be dark fog on the lake. "
    "Do you think its more likely for parrot can sing a song then for a goat to whistle?"
)
ASSURANCE = "Also It is not impossible."
TARGET = "0x9c2f44efad0c1e852a09df9939e6daf061140caf"
EXPECTED_SETS = {"base": 99825, "assurance-addition": 45375, "all": 145200}


def word_sets(wordlist: tuple[str, ...], branch: str):
    dictionary = set(wordlist)
    blog = set(re.findall(r"[a-z]+", BLOG.lower())) & dictionary | {"fork"}
    video_text = VIDEO if branch == "base" else VIDEO + " " + ASSURANCE
    video = set(re.findall(r"[a-z]+", video_text.lower())) & dictionary
    rb, rv = {"dutch", "fiber", "fork"}, {"fog", "parrot"}
    bags = set()
    for bc in itertools.combinations(sorted(blog - rb), 3):
        bs = rb | set(bc)
        for vc in itertools.combinations(sorted(video - rv), 4):
            vs = rv | set(vc)
            if bs & vs or (branch == "assurance-addition" and "also" not in vs):
                continue
            bags.add(tuple(sorted(bs | vs)))
    if len(bags) != EXPECTED_SETS[branch]:
        raise ValueError("literal pool count differs from independently reconstructed model")
    return sorted(bags)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", choices=tuple(EXPECTED_SETS), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-orders", type=int, default=100_000_000)
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new directory")
    if args.target_orders <= 0:
        parser.error("target-orders must be positive")
    wordlist_path = ROOT / "assets/bip39-english.txt"
    bags = word_sets(load_wordlist(wordlist_path), args.branch)
    tasks = [
        {
            "family": "literal-6-plus-6",
            "label": " ".join(bag),
            "words": list(bag),
            "anchors": {"1": "dutch", "5": "fog", "12": "parrot"},
            "forbidden_positions": {},
        }
        for bag in bags
    ]
    raw = build_manifest(
        target_address=TARGET,
        tasks=tasks,
        wordlist_path=wordlist_path,
        metadata={
            "model": "literal-6-plus-6",
            "branch": args.branch,
            "blog_carriers": BLOG,
            "video_carriers": VIDEO,
            "assurance": ASSURANCE if args.branch != "base" else None,
            "fork_source": "archived blog tag ethereum fork",
            "blog_source": "https://bitcointalk.org/index.php?topic=5225392.0",
            "video_source": "https://www.youtube.com/watch?v=w4mpiuBP_aY",
            "distinct_words": True,
            "source_split": [6, 6],
            "prior_coverage_subtracted": False,
        },
    )
    manifest_path = args.output / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, wordlist_path)
    validate_cuda_manifest(manifest)
    if manifest.expected_orders != len(bags) * 362880:
        raise ValueError("unexpected anchored permutation total")
    command_plan(
        argparse.Namespace(
            manifest=manifest_path,
            wordlist=wordlist_path,
            output=args.output / "plan",
            target_orders=args.target_orders,
        )
    )
    report = {
        "status": "prepared_not_searched",
        "branch": args.branch,
        "manifest_id": manifest.manifest_id,
        "tasks": len(bags),
        "expected_orders": manifest.expected_orders,
    }
    if args.bundle:
        report["bundle"] = create_bundle(
            manifest_path, args.output / "plan", wordlist_path, args.output / "job.puzzlegpu.zip"
        )
    write_json(args.output / "export-report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

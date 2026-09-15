#!/usr/bin/env python3
"""Export the source-balanced ``winter`` frontier; never search it here."""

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
sys.path.insert(0, str(ROOT / "scripts"))

from export_g5_manifest import CORE, completed_multisets, sha256_file
from export_literal_manifest import TARGET

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

BLOG = (
    "round", "market", "possible", "cattle", "forest", "wood",
    "dinner", "fresh", "season", "only", "because",
)
VIDEO = (
    "sing", "song", "can", "goat", "lake", "expect", "easy",
    "also", "there", "will", "you", "more", "then",
)
EXPECTED_LITERAL_BAGS = 47_190
EXPECTED_IMPOSSIBLE_BAGS = 9_360
COMPLETED_MANIFESTS = (
    "plans/g5-repaired/manifest.json",
    "plans/g5-repeated-there/manifest.json",
)


def prior_multisets() -> tuple[set[tuple[str, ...]], list[dict[str, object]]]:
    prior, sources = completed_multisets()
    for name in COMPLETED_MANIFESTS:
        path = ROOT / name
        raw = json.loads(path.read_text())
        prior.update(tuple(sorted(task["words"])) for task in raw["tasks"])
        sources.append({
            "path": f"gpu-runner/{name}",
            "sha256": sha256_file(path),
            "rows": len(raw["tasks"]),
            "contract_eligible_rows": len(raw["tasks"]),
            "manifest_id": raw["manifest_id"],
        })
    return prior, sources


def frontier() -> tuple[list[tuple[str, ...]], dict[str, object]]:
    literal = {
        tuple(sorted((*CORE, "winter", *blog, *video)))
        for blog in itertools.combinations(BLOG, 3)
        for video in itertools.combinations(VIDEO, 3)
    }
    # Sensitivity for the author's conspicuous "not impossible" sentence:
    # assign derived BIP39 ``possible`` to the video half, leaving three literal
    # blog carriers and two other video carriers. Source allocation matters even
    # though the CUDA engine ultimately searches canonical word multisets.
    blog_without_possible = tuple(word for word in BLOG if word != "possible")
    impossible = {
        tuple(sorted((*CORE, "winter", "possible", *blog, *video)))
        for blog in itertools.combinations(blog_without_possible, 3)
        for video in itertools.combinations(VIDEO, 2)
    }
    if len(literal) != EXPECTED_LITERAL_BAGS:
        raise ValueError(f"unexpected literal-winter universe: {len(literal)}")
    if len(impossible) != EXPECTED_IMPOSSIBLE_BAGS:
        raise ValueError(f"unexpected impossible sensitivity: {len(impossible)}")
    raw = literal | impossible
    prior, sources = prior_multisets()
    novel = sorted(raw - prior)
    return novel, {
        "literal_winter_sets": len(literal),
        "impossible_to_possible_sets": len(impossible),
        "cross_family_overlap": len(literal) + len(impossible) - len(raw),
        "raw_unique_sets": len(raw),
        "prior_overlap": len(raw & prior),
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
    vocabulary = {*CORE, "winter", *BLOG, *VIDEO}
    if not vocabulary <= wordlist:
        raise ValueError(f"non-BIP39 winter vocabulary: {sorted(vocabulary - wordlist)}")
    bags, coverage = frontier()
    normalized_path = RESEARCH_ROOT / "new/analysis/normalized-search-evidence.json"
    normalized = json.loads(normalized_path.read_text())
    tasks = [{
        "family": "winter-source-balanced-frontier",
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
            "model": "winter-source-balanced-frontier",
            "required_words": [*CORE, "winter"],
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "source_split": [6, 6],
            "families": [
                "literal winter: blog core + 3 blog; video core/winter + 3 video",
                "impossible sensitivity: blog core + 3 blog; video core/winter/possible + 2 video",
            ],
            "provenance_note": (
                "winter is the sole exact BIP39 token in the description hook; "
                "possible is also tested as the BIP39 substring of video impossible"
            ),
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
    expected_orders = len(bags) * 362_880
    if manifest.expected_orders != expected_orders:
        raise ValueError("unexpected winter anchored order count")
    command_plan(argparse.Namespace(
        manifest=manifest_path,
        wordlist=wordlist_path,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report = {
        "status": "prepared_not_searched",
        "branch": "winter-frontier",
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

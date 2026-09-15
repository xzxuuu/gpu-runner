#!/usr/bin/env python3
"""Export one bounded free-order video-channel frontier; never search it here."""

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

from export_g5_manifest import CORE, sha256_file
from export_literal_manifest import TARGET
from export_winter_frontier import BLOG, prior_multisets

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

BRANCHES = ("visual-spoken", "visual-two", "visual-one", "spoken-one", "spoken-two")
VISUAL = ("atom", "link", "basic", "token", "dash")
SPOKEN = ("possible", "win")
COMPANIONS = ("winter", "expect", "easy", "lake", "also", "sing", "song", "can", "goat")
BLOG_LITERAL = tuple(word for word in BLOG if word != "possible")
EXPECTED_RAW = {
    "visual-spoken": 43_200,
    "visual-two": 43_200,
    "visual-one": 50_400,
    "spoken-one": 20_160,
    "spoken-two": 4_320,
}
WINTER_MANIFEST = "plans/winter-frontier/manifest.json"
COMPLETED_VIDEO_MANIFESTS = tuple(
    f"plans/video-channel-{branch}/manifest.json"
    for branch in ("visual-spoken", "visual-two", "visual-one")
)


def completed_multisets() -> tuple[set[tuple[str, ...]], list[dict[str, object]]]:
    prior, sources = prior_multisets()
    for name in (WINTER_MANIFEST, *COMPLETED_VIDEO_MANIFESTS):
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


def video_additions(branch: str):
    if branch == "visual-spoken":
        for visual in VISUAL:
            for spoken in SPOKEN:
                for companions in itertools.combinations(COMPANIONS, 2):
                    yield (visual, spoken, *companions)
    elif branch == "visual-two":
        for visual in itertools.combinations(VISUAL, 2):
            for companions in itertools.combinations(COMPANIONS, 2):
                yield (*visual, *companions)
    elif branch == "visual-one":
        for visual in VISUAL:
            for companions in itertools.combinations(COMPANIONS, 3):
                yield (visual, *companions)
    elif branch == "spoken-one":
        for spoken in SPOKEN:
            for companions in itertools.combinations(COMPANIONS, 3):
                yield (spoken, *companions)
    elif branch == "spoken-two":
        for companions in itertools.combinations(COMPANIONS, 2):
            yield (*SPOKEN, *companions)
    else:
        raise ValueError(f"unsupported branch {branch!r}")


def raw_frontier(branch: str) -> set[tuple[str, ...]]:
    result = {
        tuple(sorted((*CORE, *blog, *video)))
        for blog in itertools.combinations(BLOG_LITERAL, 3)
        for video in video_additions(branch)
    }
    if len(result) != EXPECTED_RAW[branch]:
        raise ValueError(f"unexpected {branch} universe: {len(result)}")
    return result


def frontier(branch: str) -> tuple[list[tuple[str, ...]], dict[str, object]]:
    raw = raw_frontier(branch)
    prior, sources = completed_multisets()
    novel = sorted(raw - prior)
    return novel, {
        "raw_unique_sets": len(raw),
        "prior_overlap": len(raw & prior),
        "novel_sets": len(novel),
        "prior_sources": sources,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True, choices=BRANCHES)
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
    vocabulary = {*CORE, *BLOG_LITERAL, *VISUAL, *SPOKEN, *COMPANIONS}
    if not vocabulary <= wordlist:
        raise ValueError(f"non-BIP39 video-channel vocabulary: {sorted(vocabulary - wordlist)}")
    bags, coverage = frontier(args.branch)
    if not bags:
        raise ValueError(f"{args.branch} has no novel multisets after exact subtraction")

    lattice_path = RESEARCH_ROOT / "new/analysis/assumption-lattice.json"
    lattice = json.loads(lattice_path.read_text())
    tasks = [{
        "family": f"video-channel-{args.branch}",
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
            "model": f"video-channel-{args.branch}",
            "required_words": list(CORE),
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "source_split": [6, 6],
            "blog_selection": "dutch/fiber/fork plus 3 ranked literal blog/tag carriers",
            "video_selection": {
                "visual-spoken": "fog/parrot plus 1 contextual visual word, 1 literal spoken signal, and 2 strange-sentence/hook companions",
                "visual-two": "fog/parrot plus 2 contextual visual words and 2 strange-sentence/hook companions",
                "visual-one": "fog/parrot plus 1 contextual visual word and 3 strange-sentence/hook companions",
                "spoken-one": "fog/parrot plus 1 literal spoken signal and 3 strange-sentence/hook companions",
                "spoken-two": "fog/parrot plus both literal spoken signals and 2 strange-sentence/hook companions",
            }[args.branch],
            "visual_words": list(VISUAL),
            "spoken_signals": list(SPOKEN),
            "video_companions": list(COMPANIONS),
            "upstream_evidence": {
                "repository": "floflo777/open-crypto-puzzles",
                "issue": 18,
                "video_channel_blob": "457cb0614331dca68450697220a38ed2372fdda6",
                "audit": "new/analysis/upstream-reconciliation-2026-09-15.md",
            },
            "prior_coverage": coverage,
            "assumption_lattice": {
                "registry_path": "new/analysis/assumption-lattice.json",
                "registry_sha256": lattice["registry_sha256"],
                "assumption_ids": [f"H-NEXT-VIDEO-{args.branch.upper().replace('-', '-')}"]
            },
        },
    )
    manifest_path = args.output / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, wordlist_path)
    validate_cuda_manifest(manifest)
    expected_orders = len(bags) * 362_880
    if manifest.expected_orders != expected_orders:
        raise ValueError("unexpected anchored video-channel order count")
    command_plan(argparse.Namespace(
        manifest=manifest_path,
        wordlist=wordlist_path,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report = {
        "status": "prepared_not_searched",
        "branch": f"video-channel-{args.branch}",
        "manifest_id": manifest.manifest_id,
        "tasks": len(bags),
        "expected_orders": manifest.expected_orders,
        "candidate_multisets_sha256": hashlib.sha256(json.dumps(bags, separators=(",", ":")).encode()).hexdigest(),
        **coverage,
    }
    if args.bundle:
        report["bundle"] = create_bundle(manifest_path, args.output / "plan", wordlist_path, args.output / "job.puzzlegpu.zip")
    write_json(args.output / "export-report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

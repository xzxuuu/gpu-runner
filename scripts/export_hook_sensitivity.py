#!/usr/bin/env python3
"""Export one bounded hook/substring sensitivity; never search it here."""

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
from export_winter_frontier import BLOG, VIDEO, prior_multisets

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

BRANCHES = ("finish", "win", "possible")
EXPECTED_RAW = {"finish": 12_870, "win": 12_870, "possible": 34_320}
WINTER_MANIFEST = "plans/winter-frontier/manifest.json"


def completed_multisets() -> tuple[set[tuple[str, ...]], list[dict[str, object]]]:
    prior, sources = prior_multisets()
    path = ROOT / WINTER_MANIFEST
    raw = json.loads(path.read_text())
    prior.update(tuple(sorted(task["words"])) for task in raw["tasks"])
    sources.append({
        "path": f"gpu-runner/{WINTER_MANIFEST}",
        "sha256": sha256_file(path),
        "rows": len(raw["tasks"]),
        "contract_eligible_rows": len(raw["tasks"]),
        "manifest_id": raw["manifest_id"],
    })
    return prior, sources


def raw_frontier(branch: str) -> set[tuple[str, ...]]:
    if branch in {"finish", "win"}:
        result = {
            tuple(sorted((*CORE, "winter", branch, *blog, *video)))
            for blog in itertools.combinations(BLOG, 3)
            for video in itertools.combinations(VIDEO, 2)
        }
    elif branch == "possible":
        blog = tuple(word for word in BLOG if word != "possible")
        result = {
            tuple(sorted((*CORE, "possible", *blog_words, *video_words)))
            for blog_words in itertools.combinations(blog, 3)
            for video_words in itertools.combinations(VIDEO, 3)
        }
    else:
        raise ValueError(f"unsupported sensitivity {branch!r}")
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


def allocation(branch: str) -> tuple[str, str, list[str]]:
    if branch in {"finish", "win"}:
        return (
            "dutch/fiber/fork plus 3 ranked blog carriers",
            f"fog/parrot/winter/{branch} plus 2 ranked video carriers",
            [*CORE, "winter", branch],
        )
    return (
        "dutch/fiber/fork plus 3 ranked blog carriers other than possible",
        "fog/parrot/possible plus 3 ranked video carriers",
        [*CORE, "possible"],
    )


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
    vocabulary = {*CORE, "winter", "finish", "win", "possible", *BLOG, *VIDEO}
    if not vocabulary <= wordlist:
        raise ValueError(f"non-BIP39 sensitivity vocabulary: {sorted(vocabulary - wordlist)}")
    bags, coverage = frontier(args.branch)
    if not bags:
        raise ValueError(f"{args.branch} has no novel multisets after exact subtraction")
    blog_rule, video_rule, required = allocation(args.branch)
    lattice_path = RESEARCH_ROOT / "new/analysis/assumption-lattice.json"
    lattice = json.loads(lattice_path.read_text())
    tasks = [{
        "family": f"hook-{args.branch}-sensitivity",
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
            "model": f"hook-{args.branch}-sensitivity",
            "required_words": required,
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "source_split": [6, 6],
            "blog_selection": blog_rule,
            "video_selection": video_rule,
            "transformation": {
                "finish": "finish <- finished",
                "win": "win <- winter",
                "possible": "possible <- impossible without requiring winter",
            }[args.branch],
            "prior_coverage": coverage,
            "assumption_lattice": {
                "registry_path": "new/analysis/assumption-lattice.json",
                "registry_sha256": lattice["registry_sha256"],
                "assumption_ids": [f"H-NEXT-HOOK-{args.branch.upper()}"],
            },
        },
    )
    manifest_path = args.output / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, wordlist_path)
    validate_cuda_manifest(manifest)
    expected_orders = len(bags) * 362_880
    if manifest.expected_orders != expected_orders:
        raise ValueError("unexpected anchored sensitivity order count")
    command_plan(argparse.Namespace(
        manifest=manifest_path,
        wordlist=wordlist_path,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report = {
        "status": "prepared_not_searched",
        "branch": f"hook-{args.branch}",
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

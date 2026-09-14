#!/usr/bin/env python3
"""Export the corrected source-balanced G5 prose frontier; never search it."""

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

from export_literal_manifest import TARGET
from export_literal_repeat_manifest import PRIOR_DEFAULT_PATH_LEDGERS

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

BLOG_PROSE = ("act", "chase", "head", "initial", "left", "ten", "trade", "true", "sponsor")
BLOG_CARRIERS = (
    "wood", "round", "cattle", "forest", "only", "because", "dinner",
    "fresh", "season", "market", "rib", "roast", "like", "there",
)
VIDEO_CARRIERS = (
    "expect", "easy", "there", "will", "lake", "also", "you", "more",
    "can", "sing", "song", "then", "goat",
)
CORE = ("dutch", "fiber", "fork", "fog", "parrot")
EXPECTED_RAW_DISTINCT_SETS = 352_440
COMPLETED_MANIFESTS = (
    "plans/literal-repeat-base/manifest.json",
    "plans/literal-repeat-assurance-addition/manifest.json",
    "plans/g3-repaired/manifest.json",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def completed_multisets() -> tuple[set[tuple[str, ...]], list[dict[str, object]]]:
    seen: set[tuple[str, ...]] = set()
    sources: list[dict[str, object]] = []
    for name in PRIOR_DEFAULT_PATH_LEDGERS:
        path = RESEARCH_ROOT / name
        rows = 0
        accepted = 0
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                rows += 1
                row = json.loads(line)
                task = row.get("task", {})
                words = task.get("words") if isinstance(task, dict) else None
                if row.get("status") not in {"no_match", "match"} or not isinstance(words, list):
                    continue
                if all(word in words for word in ("dutch", "fog", "parrot")):
                    seen.add(tuple(sorted(str(word) for word in words)))
                    accepted += 1
        sources.append({
            "path": name,
            "sha256": sha256_file(path),
            "rows": rows,
            "contract_eligible_rows": accepted,
        })
    for name in COMPLETED_MANIFESTS:
        path = ROOT / name
        raw = json.loads(path.read_text())
        for task in raw["tasks"]:
            seen.add(tuple(sorted(task["words"])))
        sources.append({
            "path": f"gpu-runner/{name}",
            "sha256": sha256_file(path),
            "rows": len(raw["tasks"]),
            "contract_eligible_rows": len(raw["tasks"]),
            "manifest_id": raw["manifest_id"],
        })
    return seen, sources


def g5_multisets() -> tuple[list[tuple[str, ...]], dict[str, object]]:
    raw: set[tuple[str, ...]] = set()
    for prose in itertools.combinations(BLOG_PROSE, 2):
        for blog in BLOG_CARRIERS:
            for video in itertools.combinations(VIDEO_CARRIERS, 4):
                words = CORE + prose + (blog,) + video
                if len(set(words)) != 12:
                    continue
                raw.add(tuple(sorted(words)))
    ordered = sorted(raw)
    if len(ordered) != EXPECTED_RAW_DISTINCT_SETS:
        raise ValueError(f"unexpected corrected G5 distinct universe: {len(ordered)}")
    prior, sources = completed_multisets()
    novel = [words for words in ordered if words not in prior]
    return novel, {
        "raw_distinct_sets": len(ordered),
        "prior_overlap": len(ordered) - len(novel),
        "novel_sets": len(novel),
        "excluded_repeat_policy_sets": 7_920,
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
    vocabulary = set(CORE + BLOG_PROSE + BLOG_CARRIERS + VIDEO_CARRIERS)
    if not vocabulary <= wordlist:
        raise ValueError(f"non-BIP39 G5 vocabulary: {sorted(vocabulary - wordlist)}")
    bags, coverage = g5_multisets()
    normalized_path = RESEARCH_ROOT / "new/analysis/normalized-search-evidence.json"
    normalized = json.loads(normalized_path.read_text())
    tasks = [{
        "family": "g5-repaired-prose-frontier",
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
            "model": "g5-repaired-prose-frontier",
            "required_words": list(CORE),
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "source_split": [6, 6],
            "blog_selection": "dutch/fiber/fork plus 2 of 9 prose words plus 1 of 14 carriers",
            "video_selection": "fog/parrot plus 4 of 13 carriers",
            "repeat_policy": "distinct identities; cross-source there-repeat is a separate cell",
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
    if manifest.expected_orders != len(bags) * 362_880:
        raise ValueError("unexpected corrected G5 anchored order count")
    command_plan(argparse.Namespace(
        manifest=manifest_path,
        wordlist=wordlist_path,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report = {
        "status": "prepared_not_searched",
        "branch": "g5-repaired",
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

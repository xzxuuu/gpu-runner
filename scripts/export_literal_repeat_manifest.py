#!/usr/bin/env python3
"""Export the sole literal repeated-identity neighbor; never execute a search."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESEARCH_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))

from export_literal_manifest import ASSURANCE, BLOG, TARGET, VIDEO

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.native_format import validate_cuda_manifest

PRIOR_DEFAULT_PATH_LEDGERS = (
    "new/analysis/reasoned-search.jsonl",
    "new/analysis/new-surface-search.jsonl",
    "new/analysis/book-proximity-search.jsonl",
    "new/analysis/anchor-release-search.jsonl",
    "new/analysis/numeric-selector-search.jsonl",
    "new/analysis/repeated-cross-search.jsonl",
    "new/analysis/occurrence-repeat-search.jsonl",
)
EXPECTED_RAW_SETS = {"base": 9075, "assurance-addition": 3025}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prior_multisets() -> tuple[set[tuple[str, ...]], list[dict[str, object]]]:
    result: set[tuple[str, ...]] = set()
    sources = []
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
                words = task.get("words")
                if row.get("status") not in {"no_match", "match"} or not isinstance(words, list):
                    continue
                # Fixed-fog searches cover this exact rail. The general anchor
                # release ledger also contains it; cloud-only rows do not.
                if all(word in words for word in ("dutch", "fog", "parrot")):
                    result.add(tuple(sorted(words)))
                    accepted += 1
        sources.append({"path": name, "rows": rows, "eligible_rows": accepted})
    return result, sources


def word_sets(wordlist: tuple[str, ...], branch: str) -> tuple[list[tuple[str, ...]], dict]:
    dictionary = set(wordlist)
    blog = set(re.findall(r"[a-z]+", BLOG.lower())) & dictionary | {"fork"}
    video_text = VIDEO if branch == "base" else VIDEO + " " + ASSURANCE
    video = set(re.findall(r"[a-z]+", video_text.lower())) & dictionary
    required_blog = {"dutch", "fiber", "fork", "there"}
    required_video = {"fog", "parrot", "there"}
    required_video |= {"also"} if branch == "assurance-addition" else set()
    blog_choose = 6 - len(required_blog)
    video_choose = 6 - len(required_video)
    raw = {
        tuple(sorted(required_blog | set(blog_extra)))
        + tuple(sorted(required_video | set(video_extra)))
        for blog_extra in itertools.combinations(sorted(blog - required_blog), blog_choose)
        for video_extra in itertools.combinations(sorted(video - required_video), video_choose)
    }
    # Preserve two occurrences of `there` while canonicalizing all other words.
    raw_multisets = sorted(tuple(sorted(words)) for words in raw)
    if len(raw_multisets) != EXPECTED_RAW_SETS[branch]:
        raise ValueError(f"unexpected {branch} repeated-there universe: {len(raw_multisets)}")
    prior, sources = prior_multisets()
    novel = [words for words in raw_multisets if words not in prior]
    return novel, {
        "raw_sets": len(raw_multisets),
        "prior_overlap": len(raw_multisets) - len(novel),
        "novel_sets": len(novel),
        "prior_sources": sources,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", choices=tuple(EXPECTED_RAW_SETS), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-orders", type=int, default=100_000_000)
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new directory")
    wordlist_path = ROOT / "assets" / "bip39-english.txt"
    bags, coverage = word_sets(load_wordlist(wordlist_path), args.branch)
    normalized_path = RESEARCH_ROOT / "new/analysis/normalized-search-evidence.json"
    normalized = json.loads(normalized_path.read_text())
    tasks = [
        {
            "family": "literal-6-plus-6-repeat-there",
            "label": f"{args.branch} " + " ".join(words),
            "words": list(words),
            "anchors": {"1": "dutch", "5": "fog", "12": "parrot"},
            "forbidden_positions": {},
        }
        for words in bags
    ]
    raw = build_manifest(
        target_address=TARGET,
        tasks=tasks,
        wordlist_path=wordlist_path,
        metadata={
            "model": "literal-6-plus-6-repeat-there",
            "branch": args.branch,
            "required_words": ["dutch", "fog", "parrot", "fiber", "fork"],
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "repeat_policy": "there selected once from each literal source",
            "source_split": [6, 6],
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
    expected_orders = len(bags) * 181_440
    if manifest.expected_orders != expected_orders:
        raise ValueError("unexpected repeated-there anchored order count")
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
        "candidate_multisets_sha256": hashlib.sha256(
            json.dumps(bags, separators=(",", ":")).encode()
        ).hexdigest(),
        **coverage,
    }
    if args.bundle:
        report["bundle"] = create_bundle(
            manifest_path,
            args.output / "plan",
            wordlist_path,
            args.output / "job.puzzlegpu.zip",
        )
    write_json(args.output / "export-report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

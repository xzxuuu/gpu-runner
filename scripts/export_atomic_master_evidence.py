#!/usr/bin/env python3
"""Export strongest recent evidence sets for Atomic Wallet's Ethereum master key."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import command_plan
from puzzlegpu.model import Manifest, build_manifest, write_json
from puzzlegpu.native_format import validate_cuda_manifest

SOURCE_BRANCHES = ("video-channel-spoken-two", "video-channel-spoken-one", "hook-finish")
DERIVATION_PATH = "m"


def coverage_key(task: dict[str, object]) -> str:
    body = {
        "words": sorted(task["words"]),
        "anchors": task["anchors"],
        "forbidden_positions": task["forbidden_positions"],
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-orders", type=int, default=100_000_000)
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new directory")

    sources: list[dict[str, object]] = []
    tasks_by_coverage: dict[str, dict[str, object]] = {}
    target: str | None = None
    raw_tasks = 0
    for branch in SOURCE_BRANCHES:
        path = ROOT / "plans" / branch / "manifest.json"
        raw = json.loads(path.read_text())
        source_target = raw["target"]["address"]
        if target is None:
            target = source_target
        elif target != source_target:
            raise ValueError("source manifests disagree on target address")
        raw_tasks += len(raw["tasks"])
        for task in raw["tasks"]:
            tasks_by_coverage.setdefault(coverage_key(task), task)
        sources.append({
            "branch": branch,
            "manifest_id": raw["manifest_id"],
            "tasks": len(raw["tasks"]),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    if target is None:
        raise ValueError("no source manifests")

    tasks = list(tasks_by_coverage.values())
    wordlist = ROOT / "assets/bip39-english.txt"
    manifest_raw = build_manifest(
        target_address=target,
        tasks=tasks,
        wordlist_path=wordlist,
        derivation_path=DERIVATION_PATH,
        metadata={
            "model": "atomic-ethereum-master-strongest-recent-evidence",
            "assumption_ids": ["H-NEXT-ATOMIC-ETH-MASTER"],
            "derivation_algorithm": "bip39-seed-to-bip32-master-private-key-to-ethereum-address-v1",
            "derivation_rationale": (
                "historical Atomic Wallet Ethereum behavior reproduced by a public test vector"
            ),
            "source_manifests": sources,
            "deduplication": {
                "identity": "sorted word occurrences + anchors + forbidden positions",
                "input_tasks": raw_tasks,
                "unique_tasks": len(tasks),
                "removed": raw_tasks - len(tasks),
            },
        },
    )
    manifest_path = args.output / "manifest.json"
    write_json(manifest_path, manifest_raw)
    manifest = Manifest.load(manifest_path, wordlist)
    validate_cuda_manifest(manifest)
    command_plan(argparse.Namespace(
        manifest=manifest_path,
        wordlist=wordlist,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report: dict[str, object] = {
        "status": "prepared_not_searched",
        "branch": "atomic-master-evidence",
        "manifest_id": manifest.manifest_id,
        "derivation_path": manifest.derivation_path,
        "tasks": len(tasks),
        "expected_orders": manifest.expected_orders,
        "source_tasks": raw_tasks,
        "duplicates_removed": raw_tasks - len(tasks),
    }
    if args.bundle:
        report["bundle"] = create_bundle(
            manifest_path, args.output / "plan", wordlist,
            args.output / "job.puzzlegpu.zip",
        )
    write_json(args.output / "export-report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

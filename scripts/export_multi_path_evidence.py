#!/usr/bin/env python3
"""Export the strongest evidence frontier for one seed-reusing path sweep."""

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

SOURCE_MANIFEST = ROOT / "plans" / "atomic-master-evidence" / "manifest.json"
DERIVATION_PATHS = (
    "m/44'/60'/1'/0/0",
    "m/44'/60'/0'/1/0",
    "m/44'/60'/0'/0/2",
    "m/44'/60'/0'/0/3",
    "m/44'/60'/0'/0/4",
    "m/44'/60'/0'/0/5",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-orders", type=int, default=100_000_000)
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists; choose a new directory")

    source = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))
    manifest_raw = build_manifest(
        target_address=source["target"]["address"],
        tasks=source["tasks"],
        wordlist_path=ROOT / "assets" / "bip39-english.txt",
        derivation_paths=DERIVATION_PATHS,
        metadata={
            "model": "seed-reusing-six-path-strongest-evidence",
            "assumption_ids": ["H-NEXT-MULTIPATH-SENSITIVITY"],
            "source_manifest": {
                "manifest_id": source["manifest_id"],
                "sha256": hashlib.sha256(SOURCE_MANIFEST.read_bytes()).hexdigest(),
            },
            "normalization": {
                "candidate_frontier": "identical to source manifest",
                "completed_path_exclusions": [
                    "m",
                    "m/44'/60'/0'/0/0",
                    "m/44'/60'/0'/0/1",
                ],
                "seed_evaluations": len(source["tasks"]),
                "paths_per_checksum_valid_seed": len(DERIVATION_PATHS),
            },
        },
    )
    output_manifest = args.output / "manifest.json"
    write_json(output_manifest, manifest_raw)
    wordlist = ROOT / "assets" / "bip39-english.txt"
    manifest = Manifest.load(output_manifest, wordlist)
    validate_cuda_manifest(manifest)
    command_plan(argparse.Namespace(
        manifest=output_manifest,
        wordlist=wordlist,
        output=args.output / "plan",
        target_orders=args.target_orders,
    ))
    report: dict[str, object] = {
        "status": "prepared_not_searched",
        "branch": "multi-path-evidence",
        "manifest_id": manifest.manifest_id,
        "derivation_paths": list(manifest.derivation_paths),
        "tasks": len(manifest.tasks),
        "expected_seed_orders": manifest.expected_orders,
        "path_checks_per_valid_seed": len(manifest.derivation_paths),
    }
    if args.bundle:
        report["bundle"] = create_bundle(
            output_manifest,
            args.output / "plan",
            wordlist,
            args.output / "job.puzzlegpu.zip",
        )
    write_json(args.output / "export-report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

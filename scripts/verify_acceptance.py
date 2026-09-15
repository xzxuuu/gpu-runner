#!/usr/bin/env python3
"""Require both a complete negative and exact recovery of the planted wallet."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.audit import audit_receipts
from puzzlegpu.cli import load_shards
from puzzlegpu.model import Manifest, load_wordlist


def verify_acceptance(root: Path) -> None:
    wordlist_path = ROOT / "assets" / "bip39-english.txt"
    words = load_wordlist(wordlist_path)
    receipts = {}
    cases = [
        ("cpu-negative", "negative", "cpu-reference"),
        ("cuda-negative", "negative", "cuda"),
        ("cuda-planted", "planted", "cuda"),
        ("cuda-planted-boundary", "planted-boundary", "cuda"),
    ]
    if (root / "fixtures/planted-index-one/manifest.json").exists():
        cases.append(("cuda-planted-index-one", "planted-index-one", "cuda"))
    if (root / "fixtures/planted-atomic-master/manifest.json").exists():
        cases.append(("cuda-planted-atomic-master", "planted-atomic-master", "cuda"))
    if (root / "fixtures/planted-multi-path/manifest.json").exists():
        cases.append(("cuda-planted-multi-path", "planted-multi-path", "cuda"))
    if (root / "fixtures/negative-repeat/manifest.json").exists():
        cases.extend(
            [
                ("cpu-negative-repeat", "negative-repeat", "cpu-reference"),
                ("cuda-negative-repeat", "negative-repeat", "cuda"),
                ("cuda-planted-repeat", "planted-repeat", "cuda"),
            ]
        )
    for name, case, backend in cases:
        case_path = root / "fixtures" / case
        manifest = Manifest.load(case_path / "manifest.json", wordlist_path)
        shards = load_shards(case_path / "plan", manifest)
        result = audit_receipts(manifest, shards, root / name, wordlist=words)
        paths = list((root / name).glob("*.json"))
        if result.pending_shards or len(paths) != 1:
            raise ValueError(f"{name}: acceptance requires one complete fixture receipt")
        receipt = json.loads(paths[0].read_text())
        if receipt["backend"] != backend:
            raise ValueError(f"{name}: incorrect backend")
        receipts[name] = receipt
    cpu, cuda = receipts["cpu-negative"], receipts["cuda-negative"]
    if cpu["status"] != "no_match":
        raise ValueError("negative fixture unexpectedly matched")
    for field in ("enumerated", "checksum_valid", "status"):
        if cpu[field] != cuda[field]:
            raise ValueError(f"CPU/CUDA differential mismatch for {field}")
    planted = receipts["cuda-planted"]
    if planted["status"] != "match" or len(planted["matches"]) != 1:
        raise ValueError("planted fixture must recover exactly one match")
    match = planted["matches"][0]
    fixture = json.loads((root / "fixtures" / "fixture.json").read_text())
    for field, fixture_field in (
        ("address", "address"),
        ("mnemonic", "mnemonic"),
        ("entropy", "entropy"),
        ("rank", "native_rank"),
    ):
        if match[field] != fixture[fixture_field]:
            raise ValueError(f"planted fixture {field} mismatch")
    if match["cpu_verified"] is not True:
        raise ValueError("planted fixture must be CPU verified")
    if "cuda-planted-index-one" in receipts:
        index_one = receipts["cuda-planted-index-one"]
        if index_one["status"] != "match" or len(index_one["matches"]) != 1:
            raise ValueError("index-one fixture must recover exactly one match")
        index_one_match = index_one["matches"][0]
        for field, fixture_field in (
            ("address", "index_one_address"),
            ("mnemonic", "mnemonic"),
            ("entropy", "entropy"),
            ("rank", "native_rank"),
        ):
            if index_one_match[field] != fixture[fixture_field]:
                raise ValueError(f"index-one fixture {field} mismatch")
        if index_one_match["cpu_verified"] is not True:
            raise ValueError("index-one fixture must be CPU verified")
    if "cuda-planted-atomic-master" in receipts:
        atomic = receipts["cuda-planted-atomic-master"]
        if atomic["status"] != "match" or len(atomic["matches"]) != 1:
            raise ValueError("Atomic master fixture must recover exactly one match")
        atomic_match = atomic["matches"][0]
        for field, fixture_field in (
            ("address", "atomic_master_address"),
            ("mnemonic", "mnemonic"),
            ("entropy", "entropy"),
            ("rank", "native_rank"),
        ):
            if atomic_match[field] != fixture[fixture_field]:
                raise ValueError(f"Atomic master fixture {field} mismatch")
        if atomic_match["cpu_verified"] is not True:
            raise ValueError("Atomic master fixture must be CPU verified")
    if "cuda-planted-multi-path" in receipts:
        multi = receipts["cuda-planted-multi-path"]
        if multi["status"] != "match" or len(multi["matches"]) != 1:
            raise ValueError("multi-path fixture must recover exactly one match")
        multi_match = multi["matches"][0]
        for field, fixture_field in (
            ("address", "multi_path_address"),
            ("mnemonic", "mnemonic"),
            ("entropy", "entropy"),
            ("rank", "native_rank"),
            ("derivation_path", "multi_match_path"),
        ):
            if multi_match[field] != fixture[fixture_field]:
                raise ValueError(f"multi-path fixture {field} mismatch")
        if multi_match["cpu_verified"] is not True:
            raise ValueError("multi-path fixture must be CPU verified")
    if "cpu-negative-repeat" in receipts:
        repeat_cpu = receipts["cpu-negative-repeat"]
        repeat_cuda = receipts["cuda-negative-repeat"]
        for field in ("enumerated", "checksum_valid", "status"):
            if repeat_cpu[field] != repeat_cuda[field]:
                raise ValueError(f"repeated-word CPU/CUDA mismatch for {field}")
        if repeat_cuda["enumerated"] != fixture["repeated_expected_orders"]:
            raise ValueError("repeated-word fixture coverage count mismatch")
        repeated = receipts["cuda-planted-repeat"]
        if repeated["status"] != "match" or len(repeated["matches"]) != 1:
            raise ValueError("repeated-word fixture must recover exactly one match")
        repeated_match = repeated["matches"][0]
        for field, fixture_field in (
            ("address", "repeated_address"),
            ("mnemonic", "repeated_mnemonic"),
            ("rank", "repeated_native_rank"),
        ):
            if repeated_match[field] != fixture[fixture_field]:
                raise ValueError(f"repeated-word fixture {field} mismatch")
        if repeated_match["cpu_verified"] is not True:
            raise ValueError("repeated-word fixture must be CPU verified")
    boundary = receipts["cuda-planted-boundary"]
    if boundary["status"] != "match" or len(boundary["matches"]) != 1:
        raise ValueError("boundary fixture must recover exactly one match")
    boundary_match = boundary["matches"][0]
    for field, fixture_field in (
        ("address", "boundary_address"),
        ("mnemonic", "boundary_mnemonic"),
        ("entropy", "boundary_entropy"),
        ("rank", "boundary_native_rank"),
        ("task_id", "boundary_task_id"),
    ):
        if boundary_match[field] != fixture[fixture_field]:
            raise ValueError(f"boundary fixture {field} mismatch")
    if fixture["boundary_task_index"] < 16:
        raise ValueError("boundary fixture match must be after the first task batch")
    raw_offset = (fixture["boundary_task_index"] - 16) * 362880 + boundary_match["rank"]
    if raw_offset < 1048576:
        raise ValueError("boundary fixture match must be after the first raw-capacity chunk")
    if boundary_match["cpu_verified"] is not True:
        raise ValueError("boundary fixture must be CPU verified")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work_dir", type=Path)
    args = parser.parse_args()
    verify_acceptance(args.work_dir)
    print("ACCEPTANCE OK")


if __name__ == "__main__":
    main()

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
    for name, case, backend in (
        ("cpu-negative", "negative", "cpu-reference"),
        ("cuda-negative", "negative", "cuda"),
        ("cuda-planted", "planted", "cuda"),
        ("cuda-planted-boundary", "planted-boundary", "cuda"),
    ):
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

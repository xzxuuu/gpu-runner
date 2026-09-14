#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.crypto import derive_address, entropy_to_indices, entropy_to_mnemonic
from puzzlegpu.enumeration import candidate_at_native_rank
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.planner import plan_shards

WORDLIST = ROOT / "assets" / "bip39-english.txt"


def vector() -> tuple[bytes, tuple[str, ...], str]:
    words = load_wordlist(WORDLIST)
    for counter in range(1, 10_000):
        entropy = hashlib.sha256(f"puzzlegpu-acceptance-{counter}".encode()).digest()[:16]
        indices = entropy_to_indices(entropy)
        if len(set(indices)) == 12:
            mnemonic = entropy_to_mnemonic(entropy, words)
            return entropy, tuple(mnemonic.split()), derive_address(mnemonic)
    raise AssertionError("could not produce an acceptance vector")


def write_plan(manifest: Manifest, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    shards = plan_shards(manifest, 100)
    filenames: list[str] = []
    for shard in shards:
        filename = f"{shard.index:06d}-{shard.shard_id}.json"
        write_json(directory / filename, shard.to_dict())
        filenames.append(filename)
    write_json(directory / "index.json", {
        "schema": "puzzlegpu.plan/v1",
        "manifest_id": manifest.manifest_id,
        "target_orders": 100,
        "shards": filenames,
        "expected_orders": manifest.expected_orders,
    })


def write_case(root: Path, name: str, target: str, task: dict[str, object]) -> Manifest:
    case = root / name
    case.mkdir(parents=True, exist_ok=True)
    raw = build_manifest(
        target_address=target,
        tasks=[task],
        wordlist_path=WORDLIST,
        metadata={"acceptance_fixture": name},
    )
    manifest_path = case / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, WORDLIST)
    write_plan(manifest, case / "plan")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    entropy, words, address = vector()
    task = {
        "family": "acceptance",
        "label": "planted-production-shaped-nine-word-permutation",
        "words": list(words),
        # Match the puzzle's dominant search geometry: three anchors in
        # positions 1, 5, and 12, with nine distinct moving words (9! ranks).
        "anchors": {str(position): words[position - 1] for position in (1, 5, 12)},
        "forbidden_positions": {},
    }
    planted = write_case(args.output, "planted", address, task)
    negative = write_case(args.output, "negative", "0x" + "00" * 20, task)
    rank = next(
        index
        for index in range(math.factorial(9))
        if candidate_at_native_rank(
            planted.tasks[0].words,
            planted.tasks[0].anchors,
            planted.tasks[0].forbidden_positions,
            index,
        ) == words
    )
    write_json(args.output / "fixture.json", {
        "schema": "puzzlegpu.acceptance-fixture/v1",
        "entropy": entropy.hex(),
        "mnemonic": " ".join(words),
        "address": address,
        "native_rank": rank,
        "expected_orders": planted.expected_orders,
        "planted_manifest_id": planted.manifest_id,
        "negative_manifest_id": negative.manifest_id,
    })
    print(json.dumps({
        "output": str(args.output),
        "expected_orders": planted.expected_orders,
        "native_rank": rank,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

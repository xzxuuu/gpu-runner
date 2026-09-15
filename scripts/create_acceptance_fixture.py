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

from puzzlegpu.crypto import (
    checksum_valid_indices,
    derive_address,
    entropy_to_indices,
    entropy_to_mnemonic,
)
from puzzlegpu.enumeration import candidate_at_native_rank, unique_permutations
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.planner import plan_shards

WORDLIST = ROOT / "assets" / "bip39-english.txt"


def vector(
    label: str = "puzzlegpu-acceptance",
    derivation_path: str = "m/44'/60'/0'/0/0",
) -> tuple[bytes, tuple[str, ...], str]:
    words = load_wordlist(WORDLIST)
    for counter in range(1, 10_000):
        entropy = hashlib.sha256(f"{label}-{counter}".encode()).digest()[:16]
        indices = entropy_to_indices(entropy)
        if len(set(indices)) == 12:
            mnemonic = entropy_to_mnemonic(entropy, words)
            return entropy, tuple(mnemonic.split()), derive_address(mnemonic, derivation_path)
    raise AssertionError("could not produce an acceptance vector")


def repeated_vector() -> tuple[tuple[str, ...], str]:
    wordlist = load_wordlist(WORDLIST)
    word_index = {word: index for index, word in enumerate(wordlist)}
    moving = ["fiber", "fork", "there", "there", "easy", "lake", "sing", "song", "goat"]
    for permutation in unique_permutations(moving):
        candidate = ("dutch", *permutation[:3], "fog", *permutation[3:], "parrot")
        if checksum_valid_indices(tuple(word_index[word] for word in candidate)):
            mnemonic = " ".join(candidate)
            return candidate, derive_address(mnemonic)
    raise AssertionError("could not produce repeated-word acceptance vector")


def write_plan(manifest: Manifest, directory: Path, target_orders: int = 100) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    shards = plan_shards(manifest, target_orders)
    filenames: list[str] = []
    for shard in shards:
        filename = f"{shard.index:06d}-{shard.shard_id}.json"
        write_json(directory / filename, shard.to_dict())
        filenames.append(filename)
    write_json(directory / "index.json", {
        "schema": "puzzlegpu.plan/v1",
        "manifest_id": manifest.manifest_id,
        "target_orders": target_orders,
        "shards": filenames,
        "expected_orders": manifest.expected_orders,
    })


def write_case(
    root: Path,
    name: str,
    target: str,
    tasks: list[dict[str, object]],
    *,
    target_orders: int = 100,
    derivation_path: str = "m/44'/60'/0'/0/0",
    derivation_paths: list[str] | None = None,
) -> Manifest:
    case = root / name
    case.mkdir(parents=True, exist_ok=True)
    raw = build_manifest(
        target_address=target,
        tasks=tasks,
        wordlist_path=WORDLIST,
        metadata={"acceptance_fixture": name},
        derivation_path=derivation_path,
        derivation_paths=derivation_paths,
    )
    manifest_path = case / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, WORDLIST)
    write_plan(manifest, case / "plan", target_orders)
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
    planted = write_case(args.output, "planted", address, [task])
    index_one_path = "m/44'/60'/0'/0/1"
    index_one_address = derive_address(" ".join(words), index_one_path)
    planted_index_one = write_case(
        args.output,
        "planted-index-one",
        index_one_address,
        [task],
        derivation_path=index_one_path,
    )
    atomic_master_path = "m"
    atomic_master_address = derive_address(" ".join(words), atomic_master_path)
    planted_atomic_master = write_case(
        args.output,
        "planted-atomic-master",
        atomic_master_address,
        [task],
        derivation_path=atomic_master_path,
    )
    multi_paths = [
        "m/44'/60'/1'/0/0",
        "m/44'/60'/0'/1/0",
        "m/44'/60'/0'/0/2",
        "m/44'/60'/0'/0/3",
        "m/44'/60'/0'/0/4",
        "m/44'/60'/0'/0/5",
    ]
    multi_match_path = multi_paths[3]
    multi_address = derive_address(" ".join(words), multi_match_path)
    planted_multi_path = write_case(
        args.output,
        "planted-multi-path",
        multi_address,
        [task],
        derivation_paths=multi_paths,
    )
    negative = write_case(args.output, "negative", "0x" + "00" * 20, [task])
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
    repeated_words, repeated_address = repeated_vector()
    repeated_task = {
        "family": "acceptance-repeat",
        "label": "planted-canonical-repeated-moving-word",
        "words": list(repeated_words),
        "anchors": {str(position): repeated_words[position - 1] for position in (1, 5, 12)},
        "forbidden_positions": {},
    }
    repeated = write_case(args.output, "planted-repeat", repeated_address, [repeated_task])
    repeated_negative = write_case(
        args.output, "negative-repeat", "0x" + "00" * 20, [repeated_task]
    )
    repeated_rank = None
    for index in range(math.factorial(9)):
        try:
            candidate = candidate_at_native_rank(
                repeated.tasks[0].words,
                repeated.tasks[0].anchors,
                repeated.tasks[0].forbidden_positions,
                index,
            )
        except ValueError as error:
            if "non-canonical" not in str(error):
                raise
            continue
        if candidate == repeated_words:
            repeated_rank = index
            break
    if repeated_rank is None:
        raise AssertionError("repeated-word witness lacks a canonical native rank")
    boundary_vectors = [vector(f"puzzlegpu-boundary-{index:02d}") for index in range(20)]
    boundary_tasks = [
        {
            "family": "acceptance-boundary",
            "label": f"synthetic-boundary-{index:02d}",
            "words": list(boundary_words),
            "anchors": {
                str(position): boundary_words[position - 1] for position in (1, 5, 12)
            },
            "forbidden_positions": {},
        }
        for index, (_, boundary_words, _) in enumerate(boundary_vectors)
    ]
    boundary_entropy, boundary_words, boundary_address = boundary_vectors[-1]
    boundary = write_case(
        args.output,
        "planted-boundary",
        boundary_address,
        boundary_tasks,
        target_orders=len(boundary_tasks) * math.factorial(9),
    )
    boundary_rank = next(
        index
        for index in range(math.factorial(9))
        if candidate_at_native_rank(
            boundary.tasks[-1].words,
            boundary.tasks[-1].anchors,
            boundary.tasks[-1].forbidden_positions,
            index,
        )
        == boundary_words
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
        "index_one_address": index_one_address,
        "index_one_derivation_path": index_one_path,
        "index_one_manifest_id": planted_index_one.manifest_id,
        "atomic_master_address": atomic_master_address,
        "atomic_master_derivation_path": atomic_master_path,
        "atomic_master_manifest_id": planted_atomic_master.manifest_id,
        "multi_path_address": multi_address,
        "multi_match_path": multi_match_path,
        "multi_paths": multi_paths,
        "multi_path_manifest_id": planted_multi_path.manifest_id,
        "repeated_mnemonic": " ".join(repeated_words),
        "repeated_address": repeated_address,
        "repeated_native_rank": repeated_rank,
        "repeated_expected_orders": repeated.expected_orders,
        "repeated_manifest_id": repeated.manifest_id,
        "repeated_negative_manifest_id": repeated_negative.manifest_id,
        "boundary_entropy": boundary_entropy.hex(),
        "boundary_mnemonic": " ".join(boundary_words),
        "boundary_address": boundary_address,
        "boundary_native_rank": boundary_rank,
        "boundary_task_id": boundary.tasks[-1].task_id,
        "boundary_task_index": len(boundary.tasks) - 1,
        "boundary_expected_orders": boundary.expected_orders,
        "boundary_manifest_id": boundary.manifest_id,
    })
    print(json.dumps({
        "output": str(args.output),
        "expected_orders": planted.expected_orders,
        "native_rank": rank,
        "boundary_native_rank": boundary_rank,
        "boundary_task_index": len(boundary.tasks) - 1,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.crypto import entropy_to_mnemonic
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.planner import plan_shards

WORDLIST = ROOT / "assets" / "bip39-english.txt"
TASKS = 276


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--path-count", type=int, choices=(1, 4, 8), default=1)
    args = parser.parse_args()
    words = tuple(
        entropy_to_mnemonic(hashlib.sha256(b"puzzlegpu-benchmark").digest()[:16], load_wordlist(WORDLIST)).split()
    )
    task = {
        "family": "synthetic-benchmark",
        "words": list(words),
        "anchors": {str(position): words[position - 1] for position in (1, 5, 12)},
        "forbidden_positions": {},
    }
    tasks = [{**task, "label": f"synthetic-{index:03d}"} for index in range(TASKS)]
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / "manifest.json"
    paths = tuple(
        f"m/44'/60'/0'/0/{index}" for index in range(2, 2 + args.path_count)
    )
    write_json(manifest_path, build_manifest(
        target_address="0x" + "00" * 20,
        tasks=tasks,
        wordlist_path=WORDLIST,
        metadata={"synthetic_benchmark": True, "contains_real_puzzle_data": False},
        derivation_paths=paths,
    ))
    manifest = Manifest.load(manifest_path, WORDLIST)
    shards = plan_shards(manifest, manifest.expected_orders)
    if len(shards) != 1:
        raise AssertionError("benchmark fixture must have exactly one shard")
    plan_dir = args.output / "plan"
    plan_dir.mkdir(exist_ok=True)
    filename = f"000000-{shards[0].shard_id}.json"
    write_json(plan_dir / filename, shards[0].to_dict())
    write_json(plan_dir / "index.json", {
        "schema": "puzzlegpu.plan/v1", "manifest_id": manifest.manifest_id,
        "target_orders": manifest.expected_orders, "shards": [filename],
        "expected_orders": manifest.expected_orders,
    })
    print(json.dumps({
        "tasks": TASKS,
        "expected_orders": manifest.expected_orders,
        "path_count": args.path_count,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

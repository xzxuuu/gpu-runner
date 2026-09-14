#!/usr/bin/env python3
"""Export the canonical ordered rail and deterministic contiguous shard plan."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.model import load_wordlist
from puzzlegpu.ordered_rail import (
    TOTAL_PATHS,
    canonical_sha256,
    model,
    model_descriptor,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--shards", type=int, default=8)
    parser.add_argument("--target", default="0x9c2f44efad0c1e852a09df9939e6daf061140caf")
    args = parser.parse_args()
    if args.shards < 1:
        raise SystemExit("--shards must be positive")
    words = load_wordlist(ROOT / "assets" / "bip39-english.txt")
    word_index = {word: index for index, word in enumerate(words)}
    blogs, videos, patterns, pairs = model()
    descriptor = model_descriptor()
    args.output.mkdir(parents=True, exist_ok=True)
    data_path = args.output / "rail.tsv"
    with data_path.open("w", encoding="ascii", newline="\n") as output:
        output.write(
            f"PGRAIL\t1\t{descriptor['model_id']}\t"
            f"{args.target.removeprefix('0x').lower()}\t{len(blogs)}\t"
            f"{len(videos)}\t{len(pairs)}\n"
        )
        for row in blogs:
            output.write("BLOG\t" + ",".join(str(word_index[word]) for word in row) + "\n")
        for row in videos:
            output.write("VIDEO\t" + ",".join(str(word_index[word]) for word in row) + "\n")
        for video_index, pattern_index in pairs:
            mask = sum(1 << index for index, value in enumerate(patterns[pattern_index]) if value)
            output.write(f"PAIR\t{video_index}\t{mask}\n")
    quotient, remainder = divmod(TOTAL_PATHS, args.shards)
    shards = []
    start = 0
    for index in range(args.shards):
        count = quotient + (index < remainder)
        core = {"index": index, "start": start, "stop": start + count, "count": count}
        shards.append({**core, "shard_id": "railshard_" + canonical_sha256(core)[:24]})
        start += count
    plan_core = {
        "schema": "puzzlegpu.ordered-rail-plan/v1",
        "model_id": descriptor["model_id"],
        "target": args.target.lower(),
        "total_paths": TOTAL_PATHS,
        "data_sha256": __import__("hashlib").sha256(data_path.read_bytes()).hexdigest(),
        "shards": shards,
    }
    plan = {**plan_core, "plan_id": "railplan_" + canonical_sha256(plan_core)[:24]}
    (args.output / "model.json").write_text(json.dumps(descriptor, indent=2) + "\n")
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(
        json.dumps(
            {
                "model_id": descriptor["model_id"],
                "plan_id": plan["plan_id"],
                "total_paths": TOTAL_PATHS,
                "shards": len(shards),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

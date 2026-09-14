#!/usr/bin/env python3
"""Write a deliberately secret-free aggregate of a completed receipt directory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from puzzlegpu.receipts import load_receipts


def summarize(directory: Path, branch: str) -> dict[str, object]:
    receipts = load_receipts(directory)
    statuses = {receipt["status"] for receipt in receipts.values()}
    matches = sum(len(receipt["matches"]) for receipt in receipts.values())
    return {
        "schema": "puzzlegpu.runpod-summary/v1",
        "branch": branch,
        "status": "match" if "match" in statuses else "no_match",
        "completed_shards": len(receipts),
        "enumerated": sum(receipt["enumerated"] for receipt in receipts.values()),
        "checksum_valid": sum(receipt["checksum_valid"] for receipt in receipts.values()),
        "match_count": matches,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = summarize(args.receipts, args.branch)
    args.output.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify native rail output and reconstruct its planted match on the CPU."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.crypto import derive_address
from puzzlegpu.ordered_rail import decode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("positive_output", type=Path)
    parser.add_argument("negative_output", type=Path)
    args = parser.parse_args()
    expected = json.loads((args.fixture / "acceptance.json").read_text())
    lines = [line.split("\t") for line in args.positive_output.read_text().splitlines()]
    matches = [line for line in lines if line[0] == "MATCH"]
    results = [line for line in lines if line[0] == "RESULT"]
    if len(matches) != 1 or len(results) != 1 or results[0][1] != "match":
        raise SystemExit("rail acceptance did not return exactly one match result")
    match = matches[0]
    if len(match) != 5 or match[1] != "rail":
        raise SystemExit("malformed rail match protocol")
    ordinal = int(match[2])
    mnemonic = " ".join(decode(ordinal))
    actual = {
        "ordinal": ordinal,
        "mnemonic_sha256": hashlib.sha256(mnemonic.encode()).hexdigest(),
        "address": derive_address(mnemonic).removeprefix("0x"),
        "entropy": match[3],
        "reported_address": match[4],
    }
    for field in ("ordinal", "mnemonic_sha256", "entropy", "address"):
        if actual[field] != expected[field]:
            raise SystemExit(f"rail acceptance {field} mismatch")
    if actual["reported_address"] != expected["address"]:
        raise SystemExit("rail acceptance GPU address mismatch")
    if not (expected["ordinal"] > 1_048_576 and expected["ordinal"] < expected["stop"]):
        raise SystemExit("rail planted match does not cross the capacity boundary")

    negative_lines = [line.split("\t") for line in args.negative_output.read_text().splitlines()]
    negative_matches = [line for line in negative_lines if line[0] == "MATCH"]
    negative_results = [line for line in negative_lines if line[0] == "RESULT"]
    if negative_matches or len(negative_results) != 1:
        raise SystemExit("rail negative acceptance returned an invalid protocol")
    result = negative_results[0]
    if len(result) != 5 or result[1] != "no_match":
        raise SystemExit("rail negative acceptance did not return no_match")
    expected_enumerated = expected["negative_stop"] - expected["negative_start"]
    if int(result[2]) != expected_enumerated:
        raise SystemExit("rail negative acceptance coverage mismatch")
    if int(result[3]) != expected["negative_checksum_valid"]:
        raise SystemExit("rail negative acceptance checksum-valid count mismatch")
    print("RAIL ACCEPTANCE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

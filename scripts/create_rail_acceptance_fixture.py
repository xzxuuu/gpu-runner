#!/usr/bin/env python3
"""Create a planted ordered-rail range that crosses a capacity boundary."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puzzlegpu.crypto import checksum_valid_indices, derive_address
from puzzlegpu.model import load_wordlist
from puzzlegpu.ordered_rail import decode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start, planted, stop = 0, 1_354_268, 1_500_000
    candidate = decode(planted)
    mnemonic = " ".join(candidate)
    address = derive_address(mnemonic)
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/export_ordered_rail.py"),
            str(args.output),
            "--shards",
            "8",
            "--target",
            address,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    word_index = {
        word: index for index, word in enumerate(load_wordlist(ROOT / "assets/bip39-english.txt"))
    }
    indices = [word_index[word] for word in candidate]
    if not checksum_valid_indices(tuple(indices)):
        raise AssertionError("ordered-rail planted candidate must be checksum-valid")
    negative_start, negative_stop = 0, 100_000
    negative_checksum_valid = sum(
        checksum_valid_indices(tuple(word_index[word] for word in decode(ordinal)))
        for ordinal in range(negative_start, negative_stop)
    )
    combined = 0
    for index in indices:
        combined = (combined << 11) | index
    expected = {
        "start": start,
        "stop": stop,
        "ordinal": planted,
        "mnemonic_sha256": hashlib.sha256(mnemonic.encode()).hexdigest(),
        "entropy": (combined >> 4).to_bytes(16, "big").hex(),
        "address": address.removeprefix("0x"),
        "negative_start": negative_start,
        "negative_stop": negative_stop,
        "negative_checksum_valid": negative_checksum_valid,
    }
    (args.output / "acceptance.json").write_text(json.dumps(expected, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

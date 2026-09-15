#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "native" / "vendor" / "sally"
WORDLIST = ROOT / "assets" / "bip39-english.txt"
WORDLIST_SHA256 = "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main() -> int:
    lock = json.loads((VENDOR / "UPSTREAM.json").read_text(encoding="utf-8"))
    modifications = lock.get("local_modifications", {})
    failures: list[str] = []
    for filename, expected in lock["files"].items():
        path = VENDOR / filename
        actual = digest(path) if path.is_file() else "missing"
        modification = modifications.get(filename)
        if modification is not None:
            if modification.get("upstream_sha256") != expected:
                failures.append(
                    f"{filename}: local modification upstream hash does not match files lock"
                )
            expected = modification.get("current_sha256", "missing-current-sha256")
        if actual != expected:
            failures.append(f"{filename}: {actual} != {expected}")
    actual_wordlist = digest(WORDLIST)
    if actual_wordlist != WORDLIST_SHA256:
        failures.append(f"wordlist: {actual_wordlist} != {WORDLIST_SHA256}")
    report = {
        "vendor_repository": lock["repository"],
        "vendor_commit": lock["commit"],
        "vendor_files": len(lock["files"]),
        "locally_modified_vendor_files": sorted(modifications),
        "wordlist_sha256": actual_wordlist,
        "status": "ok" if not failures else "failed",
        "failures": failures,
    }
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

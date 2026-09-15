#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from puzzlegpu.vendor import file_digest, verify_vendor_lock

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "native" / "vendor" / "sally"
WORDLIST = ROOT / "assets" / "bip39-english.txt"
WORDLIST_SHA256 = "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda"


def main() -> int:
    lock, failures = verify_vendor_lock(VENDOR / "UPSTREAM.json")
    modifications = lock.get("local_modifications", {})
    actual_wordlist = file_digest(WORDLIST)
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

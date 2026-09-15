from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def file_digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def verify_vendor_lock(lock_path: Path) -> tuple[dict[str, Any], list[str]]:
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    modifications = lock.get("local_modifications", {})
    failures: list[str] = []
    for filename, upstream_expected in lock["files"].items():
        modification = modifications.get(filename)
        expected = upstream_expected
        if modification is not None:
            if modification.get("upstream_sha256") != upstream_expected:
                failures.append(
                    f"{filename}: local modification upstream hash does not match files lock"
                )
            expected = modification.get("current_sha256", "missing-current-sha256")
        path = lock_path.parent / filename
        actual = file_digest(path) if path.is_file() else "missing"
        if actual != expected:
            failures.append(f"{filename}: {actual} != {expected}")
    return lock, failures

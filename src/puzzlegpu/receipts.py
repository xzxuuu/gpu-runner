from __future__ import annotations

import json
import math
import os
import platform
import re
import tempfile
from pathlib import Path
from typing import Any

from .canonical import canonical_json_bytes, content_id, without_keys

RECEIPT_SCHEMA = "puzzlegpu.receipt/v1"
RECEIPT_ID = re.compile(r"^receipt_[0-9a-f]{24}$")
MANIFEST_ID = re.compile(r"^manifest_[0-9a-f]{24}$")
SHARD_ID = re.compile(r"^shard_[0-9a-f]{24}$")


def build_receipt(
    *,
    manifest_id: str,
    shard_id: str,
    backend: str,
    status: str,
    enumerated: int,
    checksum_valid: int,
    matches: list[dict[str, Any]],
    elapsed_seconds: float,
    engine: dict[str, Any],
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "manifest_id": manifest_id,
        "shard_id": shard_id,
        "backend": backend,
        "status": status,
        "enumerated": enumerated,
        "checksum_valid": checksum_valid,
        "matches": matches,
        "elapsed_seconds": round(elapsed_seconds, 6),
        "engine": engine,
        "host": {
            "system": platform.system(),
            "machine": platform.machine(),
        },
    }
    return {"receipt_id": content_id("receipt", body), **body}


def validate_receipt(raw: dict[str, Any]) -> None:
    if not isinstance(raw, dict):
        raise ValueError("receipt must be an object")
    allowed_keys = {
        "receipt_id",
        "schema",
        "manifest_id",
        "shard_id",
        "backend",
        "status",
        "enumerated",
        "checksum_valid",
        "matches",
        "elapsed_seconds",
        "engine",
        "host",
    }
    if set(raw) != allowed_keys:
        raise ValueError("receipt must contain exactly the v1 fields")
    if raw.get("schema") != RECEIPT_SCHEMA:
        raise ValueError("unsupported receipt schema")
    expected = content_id("receipt", without_keys(raw, "receipt_id"))
    if raw.get("receipt_id") != expected:
        raise ValueError(f"receipt hash mismatch: {raw.get('receipt_id')} != {expected}")
    if not RECEIPT_ID.fullmatch(str(raw.get("receipt_id", ""))):
        raise ValueError("invalid receipt ID")
    if not MANIFEST_ID.fullmatch(str(raw.get("manifest_id", ""))):
        raise ValueError("invalid receipt manifest ID")
    if not SHARD_ID.fullmatch(str(raw.get("shard_id", ""))):
        raise ValueError("invalid receipt shard ID")
    if raw.get("backend") not in {"cpu-reference", "cuda"}:
        raise ValueError("unsupported receipt backend")
    if raw.get("status") not in {"no_match", "match"}:
        raise ValueError("receipt status must be no_match or match")
    for field in ("enumerated", "checksum_valid"):
        value = raw.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"receipt {field} must be a non-negative integer")
    if raw["checksum_valid"] > raw["enumerated"]:
        raise ValueError("receipt checksum_valid cannot exceed enumerated")
    elapsed = raw.get("elapsed_seconds")
    if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)):
        raise ValueError("receipt elapsed_seconds must be numeric")
    if not math.isfinite(float(elapsed)) or elapsed < 0:
        raise ValueError("receipt elapsed_seconds must be finite and non-negative")
    if not isinstance(raw.get("matches"), list):
        raise ValueError("receipt matches must be an array")
    if not isinstance(raw.get("engine"), dict) or not isinstance(raw.get("host"), dict):
        raise ValueError("receipt engine and host must be objects")
    for match in raw["matches"]:
        if not isinstance(match, dict):
            raise ValueError("receipt match records must be objects")
        base_fields = {"task_id", "mnemonic", "address"}
        cuda_fields = base_fields | {"rank", "entropy", "cpu_verified"}
        allowed_cuda_fields = {frozenset(cuda_fields), frozenset(cuda_fields | {"derivation_path"})}
        expected_fields = (
            {frozenset(base_fields), frozenset(base_fields | {"derivation_path"})}
            if raw["backend"] != "cuda"
            else allowed_cuda_fields
        )
        if frozenset(match) not in expected_fields:
            raise ValueError(
                f"{raw['backend']} match record must contain exactly its v1 fields"
            )
        if not isinstance(match.get("task_id"), str):
            raise ValueError("receipt match task_id must be a string")
        address = match.get("address")
        if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-f]{40}", address):
            raise ValueError("receipt match address must be lowercase Ethereum hex")
        if not isinstance(match.get("mnemonic"), str):
            raise ValueError("receipt match must include its mnemonic")
        if "derivation_path" in match and not isinstance(match["derivation_path"], str):
            raise ValueError("receipt derivation_path must be a string")
        if raw["backend"] == "cuda":
            rank = match.get("rank")
            if isinstance(rank, bool) or not isinstance(rank, int) or rank < 0:
                raise ValueError("CUDA receipt match rank must be a non-negative integer")
            if not isinstance(match.get("entropy"), str) or not re.fullmatch(
                r"[0-9a-f]{32}", match["entropy"]
            ):
                raise ValueError("CUDA receipt match entropy must be 128-bit lowercase hex")
            if match.get("cpu_verified") is not True:
                raise ValueError("CUDA receipt match must be CPU verified")
            if "derivation_path" in match and not isinstance(match["derivation_path"], str):
                raise ValueError("CUDA receipt derivation_path must be a string")
    if raw["status"] == "match" and not raw.get("matches"):
        raise ValueError("match receipt has no matches")
    if raw["status"] == "no_match" and raw.get("matches"):
        raise ValueError("no_match receipt contains matches")


def atomic_write_receipt(directory: Path, receipt: dict[str, Any]) -> Path:
    validate_receipt(receipt)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{receipt['shard_id']}.json"
    payload = canonical_json_bytes(receipt) + b"\n"
    descriptor, temporary_name = tempfile.mkstemp(prefix=".receipt-", dir=directory)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        try:
            # A hard link is an atomic create-without-overwrite on the same
            # filesystem.  It prevents overlapping spot retries from silently
            # replacing a conflicting result for the same deterministic shard.
            os.link(temporary, destination)
        except FileExistsError:
            existing = json.loads(destination.read_text(encoding="utf-8"))
            validate_receipt(existing)
            comparable = (
                "manifest_id",
                "shard_id",
                "backend",
                "status",
                "enumerated",
                "checksum_valid",
                "matches",
            )
            if any(existing.get(key) != receipt.get(key) for key in comparable):
                raise FileExistsError(
                    f"conflicting receipt already exists for {receipt['shard_id']}"
                ) from None
        directory_descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(directory_descriptor)
        finally:
            os.close(directory_descriptor)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def load_receipts(directory: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not directory.exists():
        return result
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        validate_receipt(raw)
        shard_id = raw["shard_id"]
        if shard_id in result:
            raise ValueError(f"duplicate receipt for shard {shard_id}")
        result[shard_id] = raw
    return result

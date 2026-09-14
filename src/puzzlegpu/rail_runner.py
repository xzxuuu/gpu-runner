from __future__ import annotations

import json
import math
import os
import platform
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from .canonical import canonical_json_bytes, content_id, without_keys
from .crypto import derive_address
from .engine import file_sha256, run_native_rail
from .model import load_wordlist
from .ordered_rail import TOTAL_PATHS, decode, model_descriptor

SCHEMA = "puzzlegpu.ordered-rail-receipt/v1"


def _wordlist_path() -> Path:
    root = Path(os.environ.get("PUZZLEGPU_ROOT", Path(__file__).resolve().parents[2]))
    source = root / "assets" / "bip39-english.txt"
    installed = Path(sys.prefix) / "share" / "puzzlegpu" / "bip39-english.txt"
    return source if source.is_file() else installed


def load_plan(job: Path) -> dict[str, Any]:
    plan = json.loads((job / "plan.json").read_text())
    body = without_keys(plan, "plan_id")
    if plan.get("schema") != "puzzlegpu.ordered-rail-plan/v1":
        raise ValueError("unsupported ordered-rail plan schema")
    if plan.get("plan_id") != content_id("railplan", body):
        raise ValueError("ordered-rail plan hash mismatch")
    if plan.get("model_id") != model_descriptor()["model_id"]:
        raise ValueError("ordered-rail model ID mismatch")
    if plan.get("total_paths") != TOTAL_PATHS:
        raise ValueError("ordered-rail total mismatch")
    if file_sha256(job / "rail.tsv") != plan.get("data_sha256"):
        raise ValueError("ordered-rail data hash mismatch")
    header = (job / "rail.tsv").open(encoding="ascii").readline().rstrip("\n").split("\t")
    counts = model_descriptor()["counts"]
    expected_header = [
        "PGRAIL",
        "1",
        plan["model_id"],
        plan.get("target", "").removeprefix("0x"),
        str(counts["blog_subsequences"]),
        str(counts["video_subsequences"]),
        str(counts["admissible_pairs"]),
    ]
    if header != expected_header or not re.fullmatch(
        r"0x[0-9a-f]{40}", str(plan.get("target", ""))
    ):
        raise ValueError("ordered-rail header and plan disagree")
    position = 0
    seen: set[str] = set()
    for index, shard in enumerate(plan.get("shards", [])):
        core = {
            "index": index,
            "start": shard.get("start"),
            "stop": shard.get("stop"),
            "count": shard.get("count"),
        }
        if shard.get("index") != index or shard.get("shard_id") != content_id("railshard", core):
            raise ValueError("ordered-rail shard identity mismatch")
        if shard["start"] != position or shard["stop"] - shard["start"] != shard["count"]:
            raise ValueError("ordered-rail shard coverage is not contiguous")
        if shard["shard_id"] in seen:
            raise ValueError("duplicate ordered-rail shard")
        seen.add(shard["shard_id"])
        position = shard["stop"]
    if not seen or position != TOTAL_PATHS:
        raise ValueError("ordered-rail plan does not cover the full model")
    return plan


def _entropy(candidate: tuple[str, ...], word_index: dict[str, int]) -> str:
    combined = 0
    for word in candidate:
        combined = (combined << 11) | word_index[word]
    return (combined >> 4).to_bytes(16, "big").hex()


def validate_receipt(receipt: dict[str, Any], plan: dict[str, Any]) -> None:
    fields = {
        "receipt_id",
        "schema",
        "plan_id",
        "model_id",
        "shard_id",
        "start",
        "stop",
        "status",
        "enumerated",
        "checksum_valid",
        "matches",
        "elapsed_seconds",
        "engine",
        "host",
    }
    if set(receipt) != fields or receipt.get("schema") != SCHEMA:
        raise ValueError("invalid ordered-rail receipt fields")
    if receipt.get("receipt_id") != content_id("railreceipt", without_keys(receipt, "receipt_id")):
        raise ValueError("ordered-rail receipt hash mismatch")
    if receipt.get("plan_id") != plan["plan_id"] or receipt.get("model_id") != plan["model_id"]:
        raise ValueError("ordered-rail receipt plan/model mismatch")
    shard = next(
        (item for item in plan["shards"] if item["shard_id"] == receipt.get("shard_id")), None
    )
    if (
        shard is None
        or receipt.get("start") != shard["start"]
        or receipt.get("stop") != shard["stop"]
    ):
        raise ValueError("ordered-rail receipt shard mismatch")
    if receipt.get("status") not in {"match", "no_match"}:
        raise ValueError("invalid ordered-rail receipt status")
    if any(
        isinstance(receipt.get(field), bool) or not isinstance(receipt.get(field), int)
        for field in ("enumerated", "checksum_valid")
    ):
        raise ValueError("invalid ordered-rail receipt counters")
    if not 0 <= receipt["checksum_valid"] <= receipt["enumerated"] <= shard["count"]:
        raise ValueError("impossible ordered-rail receipt counters")
    if receipt["status"] == "no_match" and receipt["enumerated"] != shard["count"]:
        raise ValueError("incomplete ordered-rail no-match receipt")
    matches = receipt.get("matches")
    if (
        not isinstance(matches, list)
        or (receipt["status"] == "match") != bool(matches)
        or len(matches) > 1
    ):
        raise ValueError("ordered-rail receipt match/status mismatch")
    for match in matches:
        if set(match) != {"ordinal", "mnemonic", "entropy", "address", "cpu_verified"}:
            raise ValueError("invalid ordered-rail match fields")
        if (
            match.get("cpu_verified") is not True
            or not shard["start"] <= match.get("ordinal", -1) < shard["stop"]
        ):
            raise ValueError("invalid ordered-rail match attribution")
        if not re.fullmatch(r"[0-9a-f]{32}", str(match.get("entropy", ""))):
            raise ValueError("invalid ordered-rail match entropy")
        if not re.fullmatch(r"0x[0-9a-f]{40}", str(match.get("address", ""))):
            raise ValueError("invalid ordered-rail match address")
        candidate = decode(match["ordinal"])
        mnemonic = " ".join(candidate)
        words = load_wordlist(_wordlist_path())
        entropy = _entropy(candidate, {word: index for index, word in enumerate(words)})
        if (
            match["mnemonic"] != mnemonic
            or match["entropy"] != entropy
            or match["address"] != derive_address(mnemonic)
            or match["address"] != plan["target"]
        ):
            raise ValueError("ordered-rail match failed independent reconstruction")
    elapsed = receipt.get("elapsed_seconds")
    if (
        isinstance(elapsed, bool)
        or not isinstance(elapsed, (int, float))
        or not math.isfinite(float(elapsed))
        or elapsed < 0
    ):
        raise ValueError("invalid ordered-rail elapsed time")
    if not isinstance(receipt.get("engine"), dict) or not isinstance(receipt.get("host"), dict):
        raise ValueError("invalid ordered-rail engine/host metadata")


def _write_receipt(directory: Path, receipt: dict[str, Any], plan: dict[str, Any]) -> Path:
    validate_receipt(receipt, plan)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{receipt['shard_id']}.json"
    descriptor, name = tempfile.mkstemp(prefix=".rail-receipt-", dir=directory)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(canonical_json_bytes(receipt) + b"\n")
            output.flush()
            os.fsync(output.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError:
            existing = json.loads(destination.read_text())
            validate_receipt(existing, plan)
            comparable = (
                "plan_id",
                "shard_id",
                "status",
                "enumerated",
                "checksum_valid",
                "matches",
            )
            if any(existing[key] != receipt[key] for key in comparable):
                raise FileExistsError(
                    f"conflicting receipt exists for {receipt['shard_id']}"
                ) from None
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def run(job: Path, receipts: Path, binary: Path, *, device: int, capacity: int) -> dict[str, Any]:
    plan = load_plan(job)
    words = load_wordlist(_wordlist_path())
    word_index = {word: index for index, word in enumerate(words)}
    for shard in plan["shards"]:
        destination = receipts / f"{shard['shard_id']}.json"
        if destination.exists():
            existing = json.loads(destination.read_text())
            validate_receipt(existing, plan)
            if existing["status"] == "match":
                return audit(job, receipts)
            continue
        result = run_native_rail(
            binary,
            job / "rail.tsv",
            start=shard["start"],
            stop=shard["stop"],
            device=device,
            capacity=capacity,
        )
        matches = []
        for raw in result.matches:
            ordinal = int(raw["ordinal"])
            candidate = decode(ordinal)
            mnemonic = " ".join(candidate)
            entropy = _entropy(candidate, word_index)
            address = derive_address(mnemonic)
            if raw["entropy"] != entropy or raw["address"] != address or address != plan["target"]:
                raise RuntimeError("GPU ordered-rail match failed CPU reconstruction")
            matches.append(
                {
                    "ordinal": ordinal,
                    "mnemonic": mnemonic,
                    "entropy": entropy,
                    "address": address,
                    "cpu_verified": True,
                }
            )
        body = {
            "schema": SCHEMA,
            "plan_id": plan["plan_id"],
            "model_id": plan["model_id"],
            "shard_id": shard["shard_id"],
            "start": shard["start"],
            "stop": shard["stop"],
            "status": result.status,
            "enumerated": result.enumerated,
            "checksum_valid": result.checksum_valid,
            "matches": matches,
            "elapsed_seconds": round(result.elapsed_seconds, 6),
            "engine": {
                "backend": "cuda",
                "binary_sha256": file_sha256(binary),
                "device": device,
                "capacity": capacity,
            },
            "host": {"system": platform.system(), "machine": platform.machine()},
        }
        receipt = {"receipt_id": content_id("railreceipt", body), **body}
        _write_receipt(receipts, receipt, plan)
        if result.status == "match":
            break
    return audit(job, receipts)


def audit(job: Path, receipts: Path) -> dict[str, Any]:
    plan = load_plan(job)
    completed = enumerated = checksum_valid = 0
    matches: list[dict[str, Any]] = []
    for shard in plan["shards"]:
        path = receipts / f"{shard['shard_id']}.json"
        if not path.exists():
            continue
        receipt = json.loads(path.read_text())
        validate_receipt(receipt, plan)
        completed += 1
        enumerated += receipt["enumerated"]
        checksum_valid += receipt["checksum_valid"]
        matches.extend(receipt["matches"])
    pending = len(plan["shards"]) - completed
    status = "match" if matches else ("no_match" if pending == 0 else "incomplete")
    return {
        "schema": "puzzlegpu.ordered-rail-audit/v1",
        "status": status,
        "plan_id": plan["plan_id"],
        "model_id": plan["model_id"],
        "completed_shards": completed,
        "pending_shards": pending,
        "enumerated": enumerated,
        "checksum_valid": checksum_valid,
        "match_count": len(matches),
        "matches": matches,
    }

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .crypto import derive_address, entropy_to_mnemonic
from .enumeration import candidate_at_native_rank
from .model import Manifest
from .planner import Shard
from .receipts import load_receipts, validate_receipt


@dataclass(frozen=True)
class AuditResult:
    total_shards: int
    completed_shards: int
    pending_shards: int
    enumerated: int
    checksum_valid: int
    matches: int


def validate_receipt_for_shard(
    manifest: Manifest,
    shard: Shard,
    receipt: dict,
    *,
    wordlist: tuple[str, ...] | None = None,
) -> None:
    """Validate identity, complete-negative coverage, and every positive result."""

    validate_receipt(receipt)
    shard_id = shard.shard_id
    if receipt["manifest_id"] != manifest.manifest_id or receipt["shard_id"] != shard_id:
        raise ValueError(f"receipt {shard_id} belongs to another manifest or shard")
    if receipt["status"] == "no_match" and receipt["enumerated"] != shard.expected_orders:
        raise ValueError(
            f"negative receipt {shard_id} covered {receipt['enumerated']} orders; "
            f"expected {shard.expected_orders}"
        )
    if receipt["status"] == "match" and not 0 < receipt["enumerated"] <= shard.expected_orders:
        raise ValueError(
            f"match receipt {shard_id} has impossible coverage {receipt['enumerated']}"
        )

    tasks = {task.task_id: task for task in manifest.tasks} if receipt["matches"] else {}
    for match in receipt["matches"]:
        task_id = match["task_id"]
        if task_id not in shard.task_ids or task_id not in tasks:
            raise ValueError(f"receipt {shard_id} match references task outside its shard")
        task = tasks[task_id]
        words = tuple(match["mnemonic"].split())
        if Counter(words) != Counter(task.words):
            raise ValueError(f"receipt {shard_id} match has the wrong task word multiset")
        if any(words[position - 1] != word for position, word in task.anchors.items()):
            raise ValueError(f"receipt {shard_id} match violates a task anchor")
        if any(
            words[position - 1] == word
            for word, positions in task.forbidden_positions.items()
            for position in positions
        ):
            raise ValueError(f"receipt {shard_id} match violates a forbidden position")
        if match["address"] != manifest.target_address:
            raise ValueError(f"receipt {shard_id} match has the wrong target address")
        path = match.get("derivation_path")
        if path is None:
            if len(manifest.derivation_paths) != 1:
                raise ValueError(f"receipt {shard_id} multi-path match omits its path")
            path = manifest.derivation_paths[0]
        if path not in manifest.derivation_paths:
            raise ValueError(f"receipt {shard_id} match path is outside its manifest")
        if derive_address(match["mnemonic"], path) != manifest.target_address:
            raise ValueError(f"receipt {shard_id} match fails independent derivation")
        if receipt["backend"] == "cuda":
            if wordlist is None:
                raise ValueError("CUDA match audit requires the locked BIP39 wordlist")
            entropy = bytes.fromhex(match["entropy"])
            if entropy_to_mnemonic(entropy, wordlist) != match["mnemonic"]:
                raise ValueError(f"receipt {shard_id} CUDA entropy disagrees with mnemonic")
            try:
                ranked_words = candidate_at_native_rank(
                    task.words,
                    task.anchors,
                    task.forbidden_positions,
                    match["rank"],
                )
            except ValueError as exc:
                raise ValueError(f"receipt {shard_id} CUDA rank is invalid: {exc}") from exc
            if tuple(match["mnemonic"].split()) != ranked_words:
                raise ValueError(f"receipt {shard_id} CUDA rank disagrees with mnemonic")


def audit_receipts(
    manifest: Manifest,
    shards: tuple[Shard, ...],
    directory: Path,
    *,
    wordlist: tuple[str, ...] | None = None,
) -> AuditResult:
    receipts = load_receipts(directory)
    known = {shard.shard_id: shard for shard in shards}
    unknown = sorted(set(receipts) - set(known))
    if unknown:
        raise ValueError(f"receipt directory contains unknown shards: {unknown[:3]}")
    enumerated = 0
    valid = 0
    matches = 0
    for shard_id, receipt in receipts.items():
        shard = known[shard_id]
        validate_receipt_for_shard(manifest, shard, receipt, wordlist=wordlist)
        enumerated += int(receipt["enumerated"])
        valid += int(receipt["checksum_valid"])
        matches += len(receipt["matches"])
    return AuditResult(
        total_shards=len(shards),
        completed_shards=len(receipts),
        pending_shards=len(shards) - len(receipts),
        enumerated=enumerated,
        checksum_valid=valid,
        matches=matches,
    )

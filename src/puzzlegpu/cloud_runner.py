from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any

from .audit import validate_receipt_for_shard
from .bundle import extract_bundle
from .model import Manifest, load_wordlist
from .planner import Shard
from .receipts import atomic_write_receipt, validate_receipt
from .storage import download, download_if_exists, join_location, put_if_absent

OUTCOME_FIELDS = (
    "manifest_id",
    "shard_id",
    "backend",
    "status",
    "enumerated",
    "checksum_valid",
    "matches",
)


def _validate_remote_receipt(
    path: Path,
    manifest: Manifest,
    shard: Shard,
    wordlist: tuple[str, ...],
) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    validate_receipt_for_shard(manifest, shard, raw, wordlist=wordlist)
    return raw


def _upload_receipt_once(local: Path, remote_uri: str) -> None:
    if put_if_absent(local, remote_uri):
        return
    with tempfile.TemporaryDirectory(prefix="puzzlegpu-conflict-") as temporary:
        existing_path = Path(temporary) / "existing.json"
        download(remote_uri, existing_path)
        existing = json.loads(existing_path.read_text(encoding="utf-8"))
        proposed = json.loads(local.read_text(encoding="utf-8"))
        validate_receipt(existing)
        validate_receipt(proposed)
        if any(existing.get(field) != proposed.get(field) for field in OUTCOME_FIELDS):
            raise FileExistsError(f"conflicting remote receipt at {remote_uri}")


def run_cloud_worker(
    *,
    bundle_uri: str,
    bundle_sha256: str,
    receipts_uri: str,
    wordlist: Path,
    native: Path,
    device: int,
    batch_tasks: int,
    capacity: int,
    worker_index: int,
    worker_count: int,
) -> bool:
    # Imports are deliberately local to keep the core modules independent of
    # CLI argument construction and cloud SDK extras.
    from .cli import CudaExecutor, _select_shards, load_shards

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="puzzlegpu-cloud-") as temporary:
        work = Path(temporary)
        archive = work / "job.puzzlegpu.zip"
        download(bundle_uri, archive)
        manifest_path, plan_directory = extract_bundle(
            archive, work / "job", expected_sha256=bundle_sha256
        )
        manifest = Manifest.load(manifest_path, wordlist)
        words = load_wordlist(wordlist)
        shards = load_shards(plan_directory, manifest)
        selected = _select_shards(shards, None, worker_index, worker_count)
        local_receipts = work / "receipts"
        local_receipts.mkdir()
        found = False
        executor = None
        executed_orders = executed_wallets = executed_shards = resumed_shards = 0
        for shard in selected:
            local = local_receipts / f"{shard.shard_id}.json"
            remote = join_location(receipts_uri, local.name)
            if download_if_exists(remote, local):
                receipt = _validate_remote_receipt(local, manifest, shard, words)
                resumed_shards += 1
            else:
                if executor is None:
                    executor = CudaExecutor(
                        manifest,
                        words,
                        native,
                        device=device,
                        batch_tasks=batch_tasks,
                        capacity=capacity,
                    )
                receipt = executor.execute(shard)
                atomic_write_receipt(local_receipts, receipt)
                _upload_receipt_once(local, remote)
                executed_shards += 1
                executed_orders += receipt["enumerated"]
                executed_wallets += receipt["checksum_valid"]
            if receipt["status"] == "match":
                found = True
                break
        print(
            json.dumps(
                {
                    "event": "cloud_worker_completed",
                    "status": "match" if found else "no_match",
                    "worker_wall_seconds": time.perf_counter() - started,
                    "executed_shards": executed_shards,
                    "resumed_shards": resumed_shards,
                    "executed_orders": executed_orders,
                    "executed_checksum_valid": executed_wallets,
                }
            )
        )
        return found


def sync_receipts(
    *,
    manifest: Manifest,
    shards: tuple[Any, ...],
    receipts_uri: str,
    destination: Path,
    wordlist: tuple[str, ...] | None = None,
) -> tuple[int, int]:
    destination.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    missing = 0
    for shard in shards:
        local = destination / f"{shard.shard_id}.json"
        remote = join_location(receipts_uri, local.name)
        if download_if_exists(remote, local):
            raw = json.loads(local.read_text(encoding="utf-8"))
            validate_receipt_for_shard(manifest, shard, raw, wordlist=wordlist)
            downloaded += 1
        else:
            missing += 1
    return downloaded, missing

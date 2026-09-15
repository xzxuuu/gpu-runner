from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import __version__
from .audit import audit_receipts, validate_receipt_for_shard
from .canonical import content_id
from .cpu_backend import run_tasks
from .crypto import derive_address, entropy_to_mnemonic, selftest
from .engine import file_sha256, run_native
from .enumeration import candidate_at_native_rank
from .estimate import estimate_run
from .model import Manifest, SearchTask, load_wordlist, write_json
from .native_format import write_native_batch
from .planner import Shard, plan_shards
from .receipts import atomic_write_receipt, build_receipt, load_receipts
from .vendor import verify_vendor_lock

ROOT = Path(os.environ.get("PUZZLEGPU_ROOT", Path(__file__).resolve().parents[2]))
_SOURCE_WORDLIST = ROOT / "assets" / "bip39-english.txt"
_INSTALLED_WORDLIST = Path(sys.prefix) / "share" / "puzzlegpu" / "bip39-english.txt"
DEFAULT_WORDLIST = _SOURCE_WORDLIST if _SOURCE_WORDLIST.is_file() else _INSTALLED_WORDLIST
DEFAULT_NATIVE = Path("/usr/local/bin/puzzlegpu-cuda")

_PROVENANCE_ENVIRONMENT = {
    "cloud_provider": "PUZZLEGPU_CLOUD_PROVIDER",
    "image_digest": "PUZZLEGPU_IMAGE_DIGEST",
    "machine_type": "PUZZLEGPU_MACHINE_TYPE",
    "accelerator": "PUZZLEGPU_ACCELERATOR",
    "gcp_task_index": "BATCH_TASK_INDEX",
    "gcp_task_count": "BATCH_TASK_COUNT",
    "aws_array_index": "AWS_BATCH_JOB_ARRAY_INDEX",
    "aws_array_size": "AWS_BATCH_JOB_ARRAY_SIZE",
}


def _execution_provenance() -> dict[str, str]:
    """Return a small allowlisted, non-secret execution identity for receipts."""

    return {
        field: os.environ[name]
        for field, name in _PROVENANCE_ENVIRONMENT.items()
        if os.environ.get(name)
    }


def load_shards(directory: Path, manifest: Manifest) -> tuple[Shard, ...]:
    index_path = directory / "index.json"
    raw_index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(raw_index, dict):
        raise ValueError("shard-plan index must be an object")
    index_keys = {"schema", "manifest_id", "target_orders", "shards", "expected_orders"}
    if set(raw_index) != index_keys:
        raise ValueError("shard-plan index must contain exactly the v1 fields")
    if raw_index.get("schema") != "puzzlegpu.plan/v1":
        raise ValueError("unsupported shard-plan schema")
    if raw_index.get("manifest_id") != manifest.manifest_id:
        raise ValueError("shard plan belongs to another manifest")
    filenames = raw_index.get("shards")
    if not isinstance(filenames, list) or not filenames:
        raise ValueError("shard-plan index must name at least one shard")
    if not all(isinstance(filename, str) for filename in filenames):
        raise ValueError("shard-plan filenames must be strings")
    if len(filenames) != len(set(filenames)):
        raise ValueError("shard-plan index contains duplicate filenames")
    target_orders = raw_index.get("target_orders")
    if isinstance(target_orders, bool) or not isinstance(target_orders, int) or target_orders <= 0:
        raise ValueError("shard-plan target_orders must be a positive integer")
    plan_expected = raw_index.get("expected_orders")
    if isinstance(plan_expected, bool) or not isinstance(plan_expected, int):
        raise ValueError("shard-plan expected_orders must be an integer")
    if plan_expected != manifest.expected_orders:
        raise ValueError("shard-plan index expected_orders does not match manifest")
    shards: list[Shard] = []
    known_tasks = {task.task_id: task for task in manifest.tasks}
    known_task_ids = set(known_tasks)
    seen_tasks: set[str] = set()
    for expected_index, filename in enumerate(filenames):
        if not isinstance(filename, str) or Path(filename).name != filename:
            raise ValueError(f"unsafe shard filename: {filename!r}")
        raw = json.loads((directory / filename).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("schema") != "puzzlegpu.shard/v1":
            raise ValueError(f"unsupported shard schema in {filename}")
        shard_keys = {
            "schema",
            "shard_id",
            "manifest_id",
            "index",
            "task_ids",
            "expected_orders",
        }
        if set(raw) != shard_keys:
            raise ValueError(f"shard {filename} must contain exactly the v1 fields")
        if raw.get("manifest_id") != manifest.manifest_id:
            raise ValueError(f"shard {filename} belongs to another manifest")
        index = raw.get("index")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError(f"shard {filename} index must be a non-negative integer")
        if index != expected_index:
            raise ValueError(f"shard {filename} has non-canonical index {index}")
        task_ids_raw = raw.get("task_ids")
        if not isinstance(task_ids_raw, list) or not all(
            isinstance(task_id, str) for task_id in task_ids_raw
        ):
            raise ValueError(f"shard {filename} task_ids must be a string array")
        task_ids = tuple(task_ids_raw)
        if not task_ids or len(task_ids) != len(set(task_ids)):
            raise ValueError(f"shard {filename} has empty or duplicate task IDs")
        unknown = sorted(set(task_ids) - known_task_ids)
        if unknown:
            raise ValueError(f"shard {filename} references unknown task {unknown[0]}")
        overlap = sorted(set(task_ids) & seen_tasks)
        if overlap:
            raise ValueError(f"task {overlap[0]} occurs in more than one shard")
        seen_tasks.update(task_ids)
        expected_orders = sum(known_tasks[task_id].expected_orders for task_id in task_ids)
        supplied_orders = raw.get("expected_orders")
        if isinstance(supplied_orders, bool) or not isinstance(supplied_orders, int):
            raise ValueError(f"shard {filename} expected_orders must be an integer")
        if supplied_orders != expected_orders:
            raise ValueError(f"shard {filename} expected_orders does not match its tasks")
        identity = {
            "manifest_id": manifest.manifest_id,
            "index": index,
            "task_ids": list(task_ids),
        }
        expected_shard_id = content_id("shard", identity)
        if raw.get("shard_id") != expected_shard_id:
            raise ValueError(
                f"shard ID mismatch in {filename}: {raw.get('shard_id')} != {expected_shard_id}"
            )
        expected_filename = f"{index:06d}-{expected_shard_id}.json"
        if filename != expected_filename:
            raise ValueError(
                f"non-canonical shard filename {filename!r}; expected {expected_filename!r}"
            )
        shard = Shard(
            shard_id=expected_shard_id,
            manifest_id=manifest.manifest_id,
            index=index,
            task_ids=task_ids,
            expected_orders=expected_orders,
        )
        shards.append(shard)
    if len({shard.shard_id for shard in shards}) != len(shards):
        raise ValueError("shard plan contains duplicate IDs")
    missing = sorted(known_task_ids - seen_tasks)
    if missing:
        raise ValueError(f"shard plan omits manifest task {missing[0]}")
    canonical = plan_shards(manifest, target_orders)
    if tuple(shards) != canonical:
        raise ValueError("shard plan does not match deterministic target_orders grouping")
    return tuple(shards)


def tasks_for_shard(manifest: Manifest, shard: Shard):
    by_id = {task.task_id: task for task in manifest.tasks}
    try:
        return tuple(by_id[task_id] for task_id in shard.task_ids)
    except KeyError as exc:
        raise ValueError(f"shard references unknown task {exc.args[0]}") from exc


def command_doctor(args: argparse.Namespace) -> int:
    selftest()
    words = load_wordlist(args.wordlist)
    wordlist_hash = hashlib.sha256(args.wordlist.read_bytes()).hexdigest()
    vendor_lock = ROOT / "native" / "vendor" / "sally" / "UPSTREAM.json"
    failures: list[str] = []
    report: dict[str, Any] = {
        "puzzlegpu_version": __version__,
        "python": sys.version.split()[0],
        "wordlist_words": len(words),
        "wordlist_sha256": wordlist_hash,
        "canonical_vector": "ok",
        "native_binary": str(args.native),
        "native_present": args.native.exists(),
    }
    if vendor_lock.is_file():
        lock, vendor_failures = verify_vendor_lock(vendor_lock)
        failures.extend(vendor_failures)
        report["vendor_commit"] = lock["commit"]
        report["vendor_hashes"] = vendor_failures if vendor_failures else "ok"
    else:
        report["vendor_hashes"] = "source-not-installed"
    if args.native.exists():
        completed = subprocess.run(
            [str(args.native), "--selftest"], text=True, capture_output=True, check=False
        )
        report["native_selftest"] = completed.stdout.strip()
        if completed.returncode != 0:
            failures.append(completed.stderr.strip() or "native selftest failed")
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


def command_validate(args: argparse.Namespace) -> int:
    manifest = Manifest.load(args.manifest, args.wordlist)
    linkage = manifest.metadata.get("assumption_lattice", {})
    print(
        json.dumps(
            {
                "manifest_id": manifest.manifest_id,
                "tasks": len(manifest.tasks),
                "expected_orders": manifest.expected_orders,
                "target": manifest.target_address,
                "assumption_ids": linkage.get("assumption_ids", []),
                "assumption_registry_sha256": linkage.get("registry_sha256"),
            },
            indent=2,
        )
    )
    return 0


def command_plan(args: argparse.Namespace) -> int:
    manifest = Manifest.load(args.manifest, args.wordlist)
    shards = plan_shards(manifest, args.target_orders)
    args.output.mkdir(parents=True, exist_ok=True)
    filenames: list[str] = []
    for shard in shards:
        filename = f"{shard.index:06d}-{shard.shard_id}.json"
        write_json(args.output / filename, shard.to_dict())
        filenames.append(filename)
    write_json(
        args.output / "index.json",
        {
            "schema": "puzzlegpu.plan/v1",
            "manifest_id": manifest.manifest_id,
            "target_orders": args.target_orders,
            "shards": filenames,
            "expected_orders": manifest.expected_orders,
        },
    )
    print(
        json.dumps(
            {
                "manifest_id": manifest.manifest_id,
                "shards": len(shards),
                "expected_orders": manifest.expected_orders,
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0


def _environment_worker_value(*names: str) -> int | None:
    values = [(name, os.environ[name]) for name in names if name in os.environ]
    if not values:
        return None
    parsed = {int(value) for _, value in values}
    if len(parsed) != 1:
        rendered = ", ".join(f"{name}={value!r}" for name, value in values)
        raise ValueError(f"conflicting worker environment values: {rendered}")
    return parsed.pop()


def _worker_identity(args: argparse.Namespace) -> tuple[int | None, int | None]:
    worker_index = args.worker_index
    worker_count = args.worker_count
    environment_index = _environment_worker_value(
        "PUZZLEGPU_WORKER_INDEX",
        "AWS_BATCH_JOB_ARRAY_INDEX",
        "BATCH_TASK_INDEX",
        "SLURM_ARRAY_TASK_ID",
    )
    environment_count = _environment_worker_value(
        "PUZZLEGPU_WORKER_COUNT",
        "AWS_BATCH_JOB_ARRAY_SIZE",
        "BATCH_TASK_COUNT",
        "SLURM_ARRAY_TASK_COUNT",
    )
    if worker_index is None:
        worker_index = environment_index
    elif environment_index is not None and worker_index != environment_index:
        raise ValueError("explicit worker index conflicts with scheduler environment")
    if worker_count is None:
        worker_count = environment_count
    elif environment_count is not None and worker_count != environment_count:
        raise ValueError("explicit worker count conflicts with scheduler environment")
    if worker_index is None and worker_count == 1:
        worker_index = 0
    if worker_index is None and worker_count is None:
        return None, None
    if worker_index is None or worker_count is None:
        raise ValueError("worker index and worker count must be supplied together")
    if worker_count <= 0 or worker_index < 0 or worker_index >= worker_count:
        raise ValueError("worker identity must satisfy 0 <= index < count")
    return worker_index, worker_count


def _select_shards(
    shards: tuple[Shard, ...],
    shard_id: str | None,
    worker_index: int | None = None,
    worker_count: int | None = None,
) -> tuple[Shard, ...]:
    if shard_id is None:
        if worker_index is None:
            return shards
        if worker_count is None:
            raise AssertionError("worker count missing")
        return tuple(shard for shard in shards if shard.index % worker_count == worker_index)
    if worker_index is not None:
        raise ValueError("--shard cannot be combined with worker index/count")
    selected = tuple(shard for shard in shards if shard.shard_id == shard_id)
    if not selected:
        raise ValueError(f"unknown shard {shard_id}")
    return selected


def command_run_cpu(args: argparse.Namespace) -> int:
    manifest = Manifest.load(args.manifest, args.wordlist)
    words = load_wordlist(args.wordlist)
    indices = {word: index for index, word in enumerate(words)}
    shards = load_shards(args.plan, manifest)
    worker_index, worker_count = _worker_identity(args)
    selected = _select_shards(shards, args.shard, worker_index, worker_count)
    completed = {} if args.checksum_only else load_receipts(args.receipts)
    for shard in selected:
        if not args.checksum_only and shard.shard_id in completed:
            validate_receipt_for_shard(
                manifest,
                shard,
                completed[shard.shard_id],
                wordlist=words,
            )
            if completed[shard.shard_id]["status"] == "match":
                return 0
            continue
        result = run_tasks(
            manifest,
            tasks_for_shard(manifest, shard),
            indices,
            derive=not args.checksum_only,
            max_orders=args.max_orders,
        )
        if args.checksum_only:
            print(
                json.dumps(
                    {
                        "mode": "checksum-only-diagnostic",
                        "receipt_written": False,
                        "shard_id": shard.shard_id,
                        **asdict(result),
                    },
                    indent=2,
                )
            )
            continue
        if args.max_orders is not None and result.enumerated < shard.expected_orders:
            print(json.dumps(asdict(result), indent=2))
            return 3
        receipt = build_receipt(
            manifest_id=manifest.manifest_id,
            shard_id=shard.shard_id,
            backend="cpu-reference",
            status="match" if result.matches else "no_match",
            enumerated=result.enumerated,
            checksum_valid=result.checksum_valid,
            matches=list(result.matches),
            elapsed_seconds=result.elapsed_seconds,
            engine={"puzzlegpu_version": __version__},
        )
        path = atomic_write_receipt(args.receipts, receipt)
        print(path)
        if result.matches:
            return 0
    return 0 if args.success_on_no_match or args.checksum_only else 1


def _verify_native_matches(
    matches: tuple[dict[str, str | int], ...],
    manifest: Manifest,
    wordlist: tuple[str, ...],
) -> list[dict[str, Any]]:
    verified: list[dict[str, Any]] = []
    if not matches:
        return verified
    tasks = {task.task_id: task for task in manifest.tasks}
    for item in matches:
        task_id = str(item["task_id"])
        if task_id not in tasks:
            raise RuntimeError(f"native MATCH references unknown task {task_id}")
        entropy = bytes.fromhex(str(item["entropy"]))
        if len(entropy) != 16:
            raise RuntimeError("native MATCH entropy is not 128 bits")
        mnemonic = entropy_to_mnemonic(entropy, wordlist)
        path = str(
            item.get("derivation_path", manifest.derivation_paths[0])
            if len(manifest.derivation_paths) == 1
            else item["derivation_path"]
        )
        if path not in manifest.derivation_paths:
            raise RuntimeError("native MATCH references a path outside the manifest")
        address = derive_address(mnemonic, path)
        if address != item["address"] or address != manifest.target_address:
            raise RuntimeError("CPU re-verification rejected native MATCH")
        try:
            ranked_words = candidate_at_native_rank(
                tasks[task_id].words,
                tasks[task_id].anchors,
                tasks[task_id].forbidden_positions,
                int(item["rank"]),
            )
        except ValueError as exc:
            raise RuntimeError(f"CPU rejected native MATCH rank: {exc}") from exc
        if mnemonic.split() != list(ranked_words):
            raise RuntimeError("CPU rejected native MATCH: rank and entropy disagree")
        verified.append({**item, "mnemonic": mnemonic, "cpu_verified": True})
    return verified


class CudaExecutor:
    """Reuse validated worker state without weakening per-shard verification."""

    def __init__(
        self,
        manifest: Manifest,
        words: tuple[str, ...],
        native: Path,
        *,
        device: int,
        batch_tasks: int,
        capacity: int,
    ) -> None:
        if not native.exists():
            raise FileNotFoundError(f"native binary not found: {native}")
        self.manifest = manifest
        self.words = words
        self.indices = {word: index for index, word in enumerate(words)}
        self.tasks: dict[str, SearchTask] = {task.task_id: task for task in manifest.tasks}
        self.native = native
        self.engine_hash = file_sha256(native)
        self.device = device
        self.batch_tasks = batch_tasks
        self.capacity = capacity

    def execute(self, shard: Shard) -> dict[str, Any]:
        started = time.perf_counter()
        manifest, words, indices = self.manifest, self.words, self.indices
        with tempfile.TemporaryDirectory(prefix="puzzlegpu-") as temporary:
            batch = Path(temporary) / "batch.pgbatch"
            write_native_batch(
                batch,
                manifest,
                shard,
                tuple(self.tasks[task_id] for task_id in shard.task_ids),
                indices,
            )
            result = run_native(
                self.native,
                batch,
                device=self.device,
                batch_tasks=self.batch_tasks,
                capacity=self.capacity,
            )
        if result.status == "no_match" and result.enumerated != shard.expected_orders:
            raise RuntimeError("native negative did not cover the complete shard")
        matches = _verify_native_matches(result.matches, manifest, words)
        receipt = build_receipt(
            manifest_id=manifest.manifest_id,
            shard_id=shard.shard_id,
            backend="cuda",
            status=result.status,
            enumerated=result.enumerated,
            checksum_valid=result.checksum_valid,
            matches=matches,
            elapsed_seconds=result.elapsed_seconds,
            engine={
                "puzzlegpu_version": __version__,
                "native_sha256": self.engine_hash,
                "device": self.device,
                "stderr": result.stderr.strip(),
                "shard_wall_seconds_before_checkpoint": time.perf_counter() - started,
                **_execution_provenance(),
            },
        )
        validate_receipt_for_shard(manifest, shard, receipt, wordlist=words)
        return receipt


def command_run_cuda(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    manifest = Manifest.load(args.manifest, args.wordlist)
    words = load_wordlist(args.wordlist)
    shards = load_shards(args.plan, manifest)
    worker_index, worker_count = _worker_identity(args)
    selected = _select_shards(shards, args.shard, worker_index, worker_count)
    completed = load_receipts(args.receipts)
    executor = None
    executed_orders = executed_wallets = executed_shards = resumed_shards = 0
    found = False
    for shard in selected:
        if shard.shard_id in completed:
            receipt = completed[shard.shard_id]
            validate_receipt_for_shard(manifest, shard, receipt, wordlist=words)
            resumed_shards += 1
        else:
            if executor is None:
                executor = CudaExecutor(
                    manifest,
                    words,
                    args.native,
                    device=args.device,
                    batch_tasks=args.batch_tasks,
                    capacity=args.capacity,
                )
            receipt = executor.execute(shard)
            path = atomic_write_receipt(args.receipts, receipt)
            print(path)
            executed_shards += 1
            executed_orders += receipt["enumerated"]
            executed_wallets += receipt["checksum_valid"]
        if receipt["status"] == "match":
            found = True
            break
    print(
        json.dumps(
            {
                "event": "cuda_worker_completed",
                "status": "match" if found else "no_match",
                "worker_wall_seconds": time.perf_counter() - started,
                "executed_shards": executed_shards,
                "resumed_shards": resumed_shards,
                "executed_orders": executed_orders,
                "executed_checksum_valid": executed_wallets,
            }
        )
    )
    return 0 if found or args.success_on_no_match else 1


def command_export_native(args: argparse.Namespace) -> int:
    manifest = Manifest.load(args.manifest, args.wordlist)
    words = load_wordlist(args.wordlist)
    indices = {word: index for index, word in enumerate(words)}
    shards = load_shards(args.plan, manifest)
    selected = _select_shards(shards, args.shard)
    if len(selected) != 1:
        raise ValueError("--shard is required when the plan has multiple shards")
    shard = selected[0]
    write_native_batch(
        args.output,
        manifest,
        shard,
        tasks_for_shard(manifest, shard),
        indices,
    )
    print(args.output)
    return 0


def command_audit(args: argparse.Namespace) -> int:
    manifest = Manifest.load(args.manifest, args.wordlist)
    shards = load_shards(args.plan, manifest)
    result = audit_receipts(
        manifest,
        shards,
        args.receipts,
        wordlist=load_wordlist(args.wordlist),
    )
    linkage = manifest.metadata.get("assumption_lattice", {})
    print(
        json.dumps(
            {
                **asdict(result),
                "manifest_id": manifest.manifest_id,
                "assumption_ids": linkage.get("assumption_ids", []),
                "assumption_registry_sha256": linkage.get("registry_sha256"),
                "closed_assumption_cells": (
                    linkage.get("assumption_ids", [])
                    if result.pending_shards == 0 and result.matches == 0
                    else []
                ),
            },
            indent=2,
        )
    )
    return 0 if result.pending_shards == 0 else 1


def command_bundle(args: argparse.Namespace) -> int:
    from .bundle import create_bundle

    result = create_bundle(args.manifest, args.plan, args.wordlist, args.output)
    print(json.dumps(result, indent=2))
    return 0


def command_run_cloud(args: argparse.Namespace) -> int:
    from .cloud_runner import run_cloud_worker

    worker_index, worker_count = _worker_identity(args)
    if worker_index is None or worker_count is None:
        raise ValueError("cloud runs require a worker index and worker count")
    found = run_cloud_worker(
        bundle_uri=args.bundle_uri,
        bundle_sha256=args.bundle_sha256,
        receipts_uri=args.receipts_uri,
        wordlist=args.wordlist,
        native=args.native,
        device=args.device,
        batch_tasks=args.batch_tasks,
        capacity=args.capacity,
        worker_index=worker_index,
        worker_count=worker_count,
    )
    print(
        json.dumps(
            {
                "worker_index": worker_index,
                "worker_count": worker_count,
                "status": "match" if found else "complete",
            },
            indent=2,
        )
    )
    # A fully searched negative is successful work to Batch schedulers.
    return 0


def command_sync_receipts(args: argparse.Namespace) -> int:
    from .cloud_runner import sync_receipts

    manifest = Manifest.load(args.manifest, args.wordlist)
    shards = load_shards(args.plan, manifest)
    downloaded, missing = sync_receipts(
        manifest=manifest,
        shards=shards,
        receipts_uri=args.receipts_uri,
        destination=args.output,
        wordlist=load_wordlist(args.wordlist),
    )
    print(json.dumps({"downloaded": downloaded, "missing": missing}, indent=2))
    return 0 if missing == 0 else 1


def command_estimate(args: argparse.Namespace) -> int:
    manifest = Manifest.load(args.manifest, args.wordlist)
    estimate = estimate_run(
        expected_orders=manifest.expected_orders,
        orders_per_second_per_gpu=args.orders_per_second,
        gpu_count=args.gpus,
        utilization=args.utilization,
        hourly_price_per_gpu=args.hourly_price,
    )
    result = asdict(estimate)
    result["elapsed_hours"] = estimate.elapsed_seconds / 3600
    result["elapsed_days"] = estimate.elapsed_seconds / 86400
    print(json.dumps(result, indent=2))
    return 0


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="puzzlegpu")
    result.add_argument("--wordlist", type=Path, default=DEFAULT_WORDLIST)
    subcommands = result.add_subparsers(dest="command", required=True)

    doctor = subcommands.add_parser("doctor")
    doctor.add_argument("--native", type=Path, default=DEFAULT_NATIVE)
    doctor.set_defaults(handler=command_doctor)

    validate = subcommands.add_parser("validate")
    validate.add_argument("manifest", type=Path)
    validate.set_defaults(handler=command_validate)

    plan = subcommands.add_parser("plan")
    plan.add_argument("manifest", type=Path)
    plan.add_argument("--target-orders", type=int, default=100_000_000)
    plan.add_argument("--output", type=Path, required=True)
    plan.set_defaults(handler=command_plan)

    for name, handler in (("run-cpu", command_run_cpu), ("run-cuda", command_run_cuda)):
        run = subcommands.add_parser(name)
        run.add_argument("manifest", type=Path)
        run.add_argument("--plan", type=Path, required=True)
        run.add_argument("--receipts", type=Path, required=True)
        run.add_argument("--shard")
        run.add_argument("--worker-index", type=int)
        run.add_argument("--worker-count", type=int)
        run.add_argument(
            "--success-on-no-match",
            action="store_true",
            help="return zero after complete negative coverage (recommended for schedulers)",
        )
        if name == "run-cpu":
            run.add_argument("--checksum-only", action="store_true")
            run.add_argument("--max-orders", type=int)
        else:
            run.add_argument("--native", type=Path, default=DEFAULT_NATIVE)
            run.add_argument(
                "--device", type=int, default=int(os.environ.get("PUZZLEGPU_DEVICE", "0"))
            )
            run.add_argument("--batch-tasks", type=int, default=16)
            run.add_argument("--capacity", type=int, default=1 << 20)
        run.set_defaults(handler=handler)

    export = subcommands.add_parser("export-native")
    export.add_argument("manifest", type=Path)
    export.add_argument("--plan", type=Path, required=True)
    export.add_argument("--shard")
    export.add_argument("--output", type=Path, required=True)
    export.set_defaults(handler=command_export_native)

    audit = subcommands.add_parser("audit")
    audit.add_argument("manifest", type=Path)
    audit.add_argument("--plan", type=Path, required=True)
    audit.add_argument("--receipts", type=Path, required=True)
    audit.set_defaults(handler=command_audit)

    bundle = subcommands.add_parser("bundle")
    bundle.add_argument("manifest", type=Path)
    bundle.add_argument("--plan", type=Path, required=True)
    bundle.add_argument("--output", type=Path, required=True)
    bundle.set_defaults(handler=command_bundle)

    cloud = subcommands.add_parser("run-cloud")
    cloud.add_argument("--bundle-uri", required=True)
    cloud.add_argument("--bundle-sha256", required=True)
    cloud.add_argument("--receipts-uri", required=True)
    cloud.add_argument("--worker-index", type=int)
    cloud.add_argument("--worker-count", type=int)
    cloud.add_argument("--native", type=Path, default=DEFAULT_NATIVE)
    cloud.add_argument("--device", type=int, default=int(os.environ.get("PUZZLEGPU_DEVICE", "0")))
    cloud.add_argument("--batch-tasks", type=int, default=16)
    cloud.add_argument("--capacity", type=int, default=1 << 20)
    cloud.set_defaults(handler=command_run_cloud)

    sync = subcommands.add_parser("sync-receipts")
    sync.add_argument("manifest", type=Path)
    sync.add_argument("--plan", type=Path, required=True)
    sync.add_argument("--receipts-uri", required=True)
    sync.add_argument("--output", type=Path, required=True)
    sync.set_defaults(handler=command_sync_receipts)

    estimate = subcommands.add_parser("estimate")
    estimate.add_argument("manifest", type=Path)
    estimate.add_argument("--orders-per-second", type=float, required=True)
    estimate.add_argument("--gpus", type=int, default=1)
    estimate.add_argument("--utilization", type=float, default=0.9)
    estimate.add_argument("--hourly-price", type=float)
    estimate.set_defaults(handler=command_estimate)
    return result


def main() -> int:
    # The Python process reconstructs a matching mnemonic for independent CPU
    # verification. Never permit that memory to be persisted in a core dump.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    args = parser().parse_args()
    try:
        return int(args.handler(args))
    except (ValueError, RuntimeError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

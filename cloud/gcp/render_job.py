#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

MAX_TASKS = 100_000
MAX_PARALLELISM = 5_000
SUPPORTED_MACHINE_TYPES = {"g2-standard-4": "nvidia-l4"}


def _plan_shard_count(index_path: Path) -> int:
    try:
        raw = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read plan index {index_path}: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("schema") != "puzzlegpu.plan/v1":
        raise ValueError("--plan-index must be a PuzzleGPU v1 plan index")
    shards = raw.get("shards")
    if (
        not isinstance(shards, list)
        or not shards
        or not all(isinstance(item, str) and Path(item).name == item for item in shards)
    ):
        raise ValueError("plan index must contain a non-empty safe shard filename array")
    if len(shards) != len(set(shards)):
        raise ValueError("plan index contains duplicate shard filenames")
    return len(shards)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a Google Batch GPU job")
    parser.add_argument("--image", required=True, help="Artifact Registry image pinned by digest")
    parser.add_argument("--bundle-uri", required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--receipts-uri", required=True)
    parser.add_argument("--service-account", required=True)
    parser.add_argument(
        "--tasks",
        type=int,
        default=1,
        help="paid GPU worker count (default: 1 canary)",
    )
    parser.add_argument(
        "--plan-index",
        type=Path,
        help="structurally checked plan/index.json used to bound the paid worker count",
    )
    parser.add_argument("--parallelism", type=int)
    parser.add_argument("--machine-type", default="g2-standard-4")
    parser.add_argument("--provisioning-model", choices=("STANDARD", "SPOT"), default="SPOT")
    parser.add_argument("--cpu-milli", type=int, default=4000)
    parser.add_argument("--memory-mib", type=int, default=8192)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.search(r"@sha256:[0-9a-f]{64}$", args.image):
        parser.error("--image must end in an immutable @sha256 digest")
    if not re.fullmatch(r"[0-9a-f]{64}", args.bundle_sha256):
        parser.error("--bundle-sha256 must be 64 lowercase hexadecimal digits")
    if not args.bundle_uri.startswith("gs://") or not args.receipts_uri.startswith("gs://"):
        parser.error("Google Batch bundle and receipt locations must use gs://")
    try:
        shard_count = _plan_shard_count(args.plan_index) if args.plan_index else None
    except ValueError as exc:
        parser.error(str(exc))
    tasks = args.tasks
    if tasks <= 0:
        parser.error("--tasks must be positive")
    if tasks > MAX_TASKS:
        parser.error(f"--tasks cannot exceed Google Batch's {MAX_TASKS:,}-task limit")
    if shard_count is not None and tasks > shard_count:
        parser.error(
            f"--tasks ({tasks}) cannot exceed the plan shard count ({shard_count}); "
            "extra GPU workers would do no work"
        )
    if args.cpu_milli <= 0 or args.memory_mib <= 0:
        parser.error("--cpu-milli and --memory-mib must be positive")
    parallelism = args.parallelism or tasks
    if not 0 < parallelism <= tasks:
        parser.error("--parallelism must be between 1 and --tasks")
    if parallelism > MAX_PARALLELISM:
        parser.error(f"--parallelism cannot exceed Google Batch's {MAX_PARALLELISM:,}-task limit")
    if args.machine_type not in SUPPORTED_MACHINE_TYPES:
        supported = ", ".join(sorted(SUPPORTED_MACHINE_TYPES))
        parser.error(
            f"unsupported or multi-GPU --machine-type {args.machine_type!r}; "
            f"CUDA v1 is acceptance-scoped to one-GPU types: {supported}"
        )

    job = {
        "taskGroups": [
            {
                "taskSpec": {
                    "runnables": [
                        {
                            "displayName": "puzzlegpu-worker",
                            "environment": {
                                "variables": {
                                    "PUZZLEGPU_CLOUD_PROVIDER": "gcp-batch",
                                    "PUZZLEGPU_IMAGE_DIGEST": args.image.rsplit("@sha256:", 1)[1],
                                    "PUZZLEGPU_MACHINE_TYPE": args.machine_type,
                                    "PUZZLEGPU_ACCELERATOR": SUPPORTED_MACHINE_TYPES[
                                        args.machine_type
                                    ],
                                }
                            },
                            "container": {
                                "imageUri": args.image,
                                "commands": [
                                    "run-cloud",
                                    "--bundle-uri",
                                    args.bundle_uri,
                                    "--bundle-sha256",
                                    args.bundle_sha256,
                                    "--receipts-uri",
                                    args.receipts_uri,
                                ],
                            },
                        }
                    ],
                    "computeResource": {
                        "cpuMilli": args.cpu_milli,
                        "memoryMib": args.memory_mib,
                    },
                    "maxRetryCount": 3,
                    "maxRunDuration": "604800s",
                },
                "taskCount": tasks,
                "parallelism": parallelism,
                # PuzzleGPU addresses CUDA device 0. This must remain one even if
                # cpuMilli or the VM shape changes; otherwise Batch may co-locate
                # competing tasks on the same physical GPU.
                "taskCountPerNode": 1,
                "runAsNonRoot": True,
            }
        ],
        "allocationPolicy": {
            "instances": [
                {
                    "installGpuDrivers": True,
                    "policy": {
                        "machineType": args.machine_type,
                        "provisioningModel": args.provisioning_model,
                        "reservation": "NO_RESERVATION",
                    },
                }
            ],
            "serviceAccount": {"email": args.service_account},
        },
        "logsPolicy": {"destination": "CLOUD_LOGGING"},
        "labels": {
            "application": "puzzlegpu",
            "accelerator": SUPPORTED_MACHINE_TYPES[args.machine_type],
            "image-digest": args.image.rsplit("@sha256:", 1)[1][:12],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

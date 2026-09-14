#!/usr/bin/env python3
"""Render the mandatory one-L4 physical acceptance gate for an image digest."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a Google Batch PuzzleGPU acceptance job")
    parser.add_argument("--image", required=True, help="Artifact Registry image pinned by digest")
    parser.add_argument("--service-account", required=True)
    parser.add_argument("--machine-type", default="g2-standard-4")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.search(r"@sha256:[0-9a-f]{64}$", args.image):
        parser.error("--image must end in an immutable @sha256 digest")
    if args.machine_type != "g2-standard-4":
        parser.error("the CUDA v1 acceptance gate is scoped to g2-standard-4 / one NVIDIA L4")

    digest = args.image.rsplit("@sha256:", 1)[1]
    job = {
        "taskGroups": [
            {
                "taskSpec": {
                    "runnables": [
                        {
                            "displayName": "puzzlegpu-physical-acceptance",
                            "environment": {
                                "variables": {
                                    "PUZZLEGPU_CLOUD_PROVIDER": "gcp-batch",
                                    "PUZZLEGPU_IMAGE_DIGEST": digest,
                                    "PUZZLEGPU_MACHINE_TYPE": args.machine_type,
                                    "PUZZLEGPU_ACCELERATOR": "nvidia-l4",
                                }
                            },
                            "container": {
                                "imageUri": args.image,
                                "entrypoint": "/opt/puzzlegpu/scripts/acceptance.sh",
                            },
                        }
                    ],
                    # Acceptance failures must remain visible; retrying the same
                    # image would blur a deterministic gate result.
                    "maxRetryCount": 0,
                    "maxRunDuration": "3600s",
                    "computeResource": {"cpuMilli": 4000, "memoryMib": 8192},
                },
                "taskCount": 1,
                "parallelism": 1,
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
                        # A correctness gate should not be interrupted by Spot.
                        "provisioningModel": "STANDARD",
                        "reservation": "NO_RESERVATION",
                    },
                }
            ],
            "serviceAccount": {"email": args.service_account},
        },
        "logsPolicy": {"destination": "CLOUD_LOGGING"},
        "labels": {
            "application": "puzzlegpu",
            "purpose": "physical-acceptance",
            "accelerator": "nvidia-l4",
            "image-digest": digest[:12],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

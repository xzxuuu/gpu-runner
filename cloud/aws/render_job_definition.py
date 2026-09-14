#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Render an AWS Batch GPU job definition")
    parser.add_argument("--image", required=True, help="ECR image URI pinned by digest")
    parser.add_argument("--job-role-arn", required=True)
    parser.add_argument("--execution-role-arn")
    parser.add_argument("--name", default="puzzlegpu")
    parser.add_argument("--vcpus", type=int, default=4)
    parser.add_argument("--memory-mib", type=int, default=8192)
    parser.add_argument("--gpus", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.search(r"@sha256:[0-9a-f]{64}$", args.image):
        parser.error("--image must end in an immutable @sha256 digest")
    if args.vcpus <= 0 or args.memory_mib <= 0 or args.gpus <= 0:
        parser.error("vCPU, memory, and GPU requirements must be positive")

    properties = {
        "image": args.image,
        "command": [
            "run-cloud",
            "--bundle-uri", "Ref::bundle_uri",
            "--bundle-sha256", "Ref::bundle_sha256",
            "--receipts-uri", "Ref::receipts_uri",
            "--worker-count", "Ref::worker_count",
        ],
        "jobRoleArn": args.job_role_arn,
        "resourceRequirements": [
            {"type": "GPU", "value": str(args.gpus)},
            {"type": "VCPU", "value": str(args.vcpus)},
            {"type": "MEMORY", "value": str(args.memory_mib)},
        ],
        "privileged": False,
        "readonlyRootFilesystem": False,
        "linuxParameters": {"initProcessEnabled": True},
        "runtimePlatform": {
            "operatingSystemFamily": "LINUX",
            "cpuArchitecture": "X86_64",
        },
    }
    if args.execution_role_arn:
        properties["executionRoleArn"] = args.execution_role_arn
    definition = {
        "jobDefinitionName": args.name,
        "type": "container",
        "parameters": {
            "bundle_uri": "s3://replace-me/job.puzzlegpu.zip",
            "bundle_sha256": "replace-me",
            "receipts_uri": "s3://replace-me/receipts/",
            "worker_count": "1",
        },
        "containerProperties": properties,
        "platformCapabilities": ["EC2"],
        "retryStrategy": {"attempts": 3},
        "timeout": {"attemptDurationSeconds": 604800},
        "propagateTags": True,
        "tags": {"application": "puzzlegpu"},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

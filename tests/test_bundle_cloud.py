from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common import WORDLIST_PATH, write_fixture

from puzzlegpu.bundle import create_bundle, extract_bundle
from puzzlegpu.cli import load_shards
from puzzlegpu.cloud_runner import run_cloud_worker, sync_receipts
from puzzlegpu.model import Manifest, load_wordlist


class BundleTests(unittest.TestCase):
    def test_bundle_is_deterministic_and_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest_path, plan_directory, _ = write_fixture(directory)
            first = directory / "first.zip"
            second = directory / "second.zip"
            result = create_bundle(manifest_path, plan_directory, WORDLIST_PATH, first)
            create_bundle(manifest_path, plan_directory, WORDLIST_PATH, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            extracted_manifest, extracted_plan = extract_bundle(
                first,
                directory / "extracted",
                expected_sha256=result["archive_sha256"],
            )
            manifest = Manifest.load(extracted_manifest, WORDLIST_PATH)
            self.assertEqual(len(load_shards(extracted_plan, manifest)), 1)
            with self.assertRaisesRegex(ValueError, "archive hash mismatch"):
                extract_bundle(
                    first,
                    directory / "wrong",
                    expected_sha256="0" * 64,
                )

    def test_bundle_accepts_canonical_repeated_moving_words(self) -> None:
        from puzzlegpu.model import build_manifest, write_json
        from puzzlegpu.planner import plan_shards

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, _, original = write_fixture(directory / "original")
            task = original.tasks[0].to_dict()
            moving_positions = [
                position for position in range(1, 13) if position not in original.tasks[0].anchors
            ]
            first, second = moving_positions[:2]
            task["words"][second - 1] = task["words"][first - 1]
            task.pop("task_id")
            task.pop("expected_orders")
            raw = build_manifest(
                target_address=original.target_address,
                tasks=[task],
                wordlist_path=WORDLIST_PATH,
            )
            manifest_path = directory / "repeat" / "manifest.json"
            write_json(manifest_path, raw)
            repeated = Manifest.load(manifest_path, WORDLIST_PATH)
            plan = directory / "repeat" / "plan"
            plan.mkdir()
            shards = plan_shards(repeated, 100)
            names = []
            for shard in shards:
                name = f"{shard.index:06d}-{shard.shard_id}.json"
                write_json(plan / name, shard.to_dict())
                names.append(name)
            write_json(
                plan / "index.json",
                {
                    "schema": "puzzlegpu.plan/v1",
                    "manifest_id": repeated.manifest_id,
                    "target_orders": 100,
                    "shards": names,
                    "expected_orders": repeated.expected_orders,
                },
            )
            result = create_bundle(
                manifest_path, plan, WORDLIST_PATH, directory / "job.zip"
            )
            self.assertEqual(result["manifest_id"], repeated.manifest_id)


class FileBackedCloudWorkerTests(unittest.TestCase):
    def test_cloud_worker_uploads_and_resumes_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest_path, plan_directory, manifest = write_fixture(
                directory, target="0x" + "00" * 20
            )
            archive = directory / "job.zip"
            bundle = create_bundle(manifest_path, plan_directory, WORDLIST_PATH, archive)
            native = directory / "fake-native"
            native.write_text("#!/bin/sh\nprintf 'RESULT\\tno_match\\t6\\t1\\t0.01\\n'\nexit 1\n")
            native.chmod(0o755)
            remote = directory / "remote-receipts"
            arguments = {
                "bundle_uri": str(archive),
                "bundle_sha256": bundle["archive_sha256"],
                "receipts_uri": str(remote),
                "wordlist": WORDLIST_PATH,
                "native": native,
                "device": 0,
                "batch_tasks": 1,
                "capacity": 8,
                "worker_index": 0,
                "worker_count": 1,
            }
            self.assertFalse(run_cloud_worker(**arguments))
            self.assertEqual(len(list(remote.glob("*.json"))), 1)
            # A retry consumes the existing remote receipt and does not invoke
            # or overwrite it. Deleting the fake binary proves that resume path.
            original = next(remote.glob("*.json")).read_bytes()
            native.unlink()
            self.assertFalse(run_cloud_worker(**arguments))
            self.assertEqual(next(remote.glob("*.json")).read_bytes(), original)

            local = directory / "synced"
            shards = load_shards(plan_directory, manifest)
            self.assertEqual(
                sync_receipts(
                    manifest=manifest,
                    shards=shards,
                    receipts_uri=str(remote),
                    destination=local,
                    wordlist=load_wordlist(WORDLIST_PATH),
                ),
                (1, 0),
            )
            self.assertEqual(
                hashlib.sha256(next(local.glob("*.json")).read_bytes()).hexdigest(),
                hashlib.sha256(original).hexdigest(),
            )


class CloudRendererTests(unittest.TestCase):
    def test_aws_and_google_renderers_emit_pinned_non_root_jobs(self) -> None:
        digest = "a" * 64
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            aws_output = directory / "aws.json"
            subprocess.run(
                [
                    sys.executable,
                    str(WORDLIST_PATH.parents[1] / "cloud/aws/render_job_definition.py"),
                    "--image",
                    f"registry.example/puzzlegpu@sha256:{digest}",
                    "--job-role-arn",
                    "arn:aws:iam::123456789012:role/puzzlegpu",
                    "--output",
                    str(aws_output),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            aws = json.loads(aws_output.read_text())
            resources = aws["containerProperties"]["resourceRequirements"]
            self.assertEqual({item["type"] for item in resources}, {"GPU", "VCPU", "MEMORY"})
            self.assertTrue(all(isinstance(item["value"], str) for item in resources))

            gcp_output = directory / "gcp.json"
            subprocess.run(
                [
                    sys.executable,
                    str(WORDLIST_PATH.parents[1] / "cloud/gcp/render_job.py"),
                    "--image",
                    f"region-docker.pkg.dev/project/repo/puzzlegpu@sha256:{digest}",
                    "--bundle-uri",
                    "gs://bucket/job.zip",
                    "--bundle-sha256",
                    digest,
                    "--receipts-uri",
                    "gs://bucket/receipts/",
                    "--service-account",
                    "puzzlegpu@project.iam.gserviceaccount.com",
                    "--tasks",
                    "2",
                    "--output",
                    str(gcp_output),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            gcp = json.loads(gcp_output.read_text())
            group = gcp["taskGroups"][0]
            self.assertTrue(group["runAsNonRoot"])
            self.assertEqual((group["taskCount"], group["parallelism"]), (2, 2))
            self.assertEqual(group["taskCountPerNode"], 1)
            self.assertTrue(gcp["allocationPolicy"]["instances"][0]["installGpuDrivers"])
            self.assertEqual(
                gcp["allocationPolicy"]["instances"][0]["policy"]["machineType"],
                "g2-standard-4",
            )
            self.assertEqual(gcp["labels"]["accelerator"], "nvidia-l4")
            self.assertEqual(gcp["labels"]["image-digest"], digest[:12])
            environment = group["taskSpec"]["runnables"][0]["environment"]["variables"]
            self.assertEqual(environment["PUZZLEGPU_IMAGE_DIGEST"], digest)
            self.assertEqual(environment["PUZZLEGPU_MACHINE_TYPE"], "g2-standard-4")
            self.assertEqual(environment["PUZZLEGPU_ACCELERATOR"], "nvidia-l4")

    def test_google_renderer_binds_workers_to_plan_and_rejects_unsafe_shapes(self) -> None:
        digest = "b" * 64
        renderer = str(WORDLIST_PATH.parents[1] / "cloud/gcp/render_job.py")
        base = [
            sys.executable,
            renderer,
            "--image",
            f"region-docker.pkg.dev/project/repo/puzzlegpu@sha256:{digest}",
            "--bundle-uri",
            "gs://bucket/job.zip",
            "--bundle-sha256",
            digest,
            "--receipts-uri",
            "gs://bucket/receipts/",
            "--service-account",
            "puzzlegpu@project.iam.gserviceaccount.com",
        ]
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, _ = write_fixture(directory)
            output = directory / "gcp.json"
            subprocess.run(
                [
                    *base,
                    "--plan-index",
                    str(plan_directory / "index.json"),
                    "--output",
                    str(output),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            group = json.loads(output.read_text())["taskGroups"][0]
            self.assertEqual((group["taskCount"], group["parallelism"]), (1, 1))

            excess = subprocess.run(
                [
                    *base,
                    "--plan-index",
                    str(plan_directory / "index.json"),
                    "--tasks",
                    "2",
                    "--output",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(excess.returncode, 0)
            self.assertIn("cannot exceed the plan shard count", excess.stderr)

            cpu_only = subprocess.run(
                [
                    *base,
                    "--machine-type",
                    "n1-standard-4",
                    "--output",
                    str(output),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(cpu_only.returncode, 0)
            self.assertIn("unsupported or multi-GPU", cpu_only.stderr)

    def test_google_acceptance_renderer_is_single_l4_standard_and_non_retrying(self) -> None:
        digest = "c" * 64
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "acceptance.json"
            subprocess.run(
                [
                    sys.executable,
                    str(WORDLIST_PATH.parents[1] / "cloud/gcp/render_acceptance_job.py"),
                    "--image",
                    f"region-docker.pkg.dev/project/repo/puzzlegpu@sha256:{digest}",
                    "--service-account",
                    "puzzlegpu@project.iam.gserviceaccount.com",
                    "--output",
                    str(output),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            job = json.loads(output.read_text())
            group = job["taskGroups"][0]
            runnable = group["taskSpec"]["runnables"][0]
            policy = job["allocationPolicy"]["instances"][0]["policy"]
            self.assertEqual(group["taskCountPerNode"], 1)
            self.assertEqual(group["taskSpec"]["maxRetryCount"], 0)
            self.assertEqual(
                runnable["container"]["entrypoint"], "/opt/puzzlegpu/scripts/acceptance.sh"
            )
            self.assertEqual(policy["machineType"], "g2-standard-4")
            self.assertEqual(policy["provisioningModel"], "STANDARD")


if __name__ == "__main__":
    unittest.main()

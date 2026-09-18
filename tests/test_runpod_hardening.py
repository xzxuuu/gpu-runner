from __future__ import annotations

import hashlib
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import WORDLIST_PATH, fixture_task

from puzzlegpu.model import Manifest, build_manifest, write_json
from puzzlegpu.planner import plan_shards
from puzzlegpu.receipts import atomic_write_receipt, build_receipt


class RunpodHardeningTests(unittest.TestCase):
    def test_publish_duplicate_gate_imports_repository_package(self) -> None:
        root = Path(__file__).parents[1]
        workflow = (root / ".github/workflows/publish-runpod.yml").read_text()
        self.assertIn(
            "PYTHONPATH=src python3 scripts/check_completed_runs.py",
            workflow,
        )
        benchmark_workflow = (root / ".github/workflows/publish-runpod-benchmarks.yml").read_text()
        self.assertIn("file: runpod/Dockerfile.benchmark", benchmark_workflow)

    def test_benchmark_requires_exact_negative_coverage(self) -> None:
        from scripts.validate_benchmark_result import validate

        good = "RESULT\tno_match\t100\t6\t2.5\n"
        self.assertEqual(validate(good, trial=2, expected_orders=100)["orders_per_second"], 40)
        for bad in (
            "RESULT\tmatch\t100\t6\t2.5\n",
            "RESULT\tno_match\t99\t6\t2.5\n",
            "RESULT\tno_match\t100\t101\t2.5\n",
            "RESULT\tno_match\t100\t6\t0\n",
            "RESULT\tno_match\t100\t6\tnan\n",
            good + good,
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate(bad, trial=2, expected_orders=100)

    def test_deployable_spoken_plans_are_in_docker_context(self) -> None:
        root = Path(__file__).parents[1]
        dockerignore = (root / ".dockerignore").read_text()
        workflow = (root / ".github/workflows/publish-runpod.yml").read_text()
        self.assertIn("Reject completed production job", workflow)
        self.assertIn("check_completed_runs.py --reject-manifest", workflow)
        for branch in (
            "multi-path-evidence",
            "video-channel-spoken-two",
            "video-channel-spoken-one",
            "hook-finish",
        ):
            self.assertIn(f"- {branch}", workflow)
            self.assertIn(f"!plans/{branch}/", dockerignore)
            self.assertIn(f"!plans/{branch}/**", dockerignore)

    def test_supervisor_derives_hard_deadline_from_budget(self) -> None:
        from scripts.runpod_supervisor import budget_seconds

        self.assertEqual(budget_seconds("1.09", "0.75"), 2477)
        with self.assertRaisesRegex(ValueError, "positive"):
            budget_seconds("0", "0.75")

    def test_production_entrypoint_has_machine_enforced_bounds(self) -> None:
        root = Path(__file__).parents[1]
        entrypoint = (root / "runpod/production-entrypoint.sh").read_text()
        self.assertIn("PUZZLEGPU_MAX_RUN_SECONDS", entrypoint)
        self.assertIn("timeout --signal=TERM --kill-after=30s", entrypoint)
        self.assertIn("PUZZLEGPU_RESULT_TTL_SECONDS", entrypoint)
        self.assertIn("serve_bounded_results.py", entrypoint)
        self.assertNotIn("python3 -m http.server", entrypoint)
        for name in ("acceptance", "benchmark", "tuning"):
            helper = (root / f"runpod/{name}-entrypoint.sh").read_text()
            self.assertIn("PUZZLEGPU_RESULT_TTL_SECONDS", helper)
            self.assertIn("serve_bounded_results.py", helper)
            self.assertNotIn("python3 -m http.server", helper)

    def test_supervisor_is_directly_executable(self) -> None:
        root = Path(__file__).parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "scripts/runpod_supervisor.py"), "--help"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--max-total-seconds", result.stdout)

    def test_supervisor_terminates_after_successful_collection(self) -> None:
        from scripts import runpod_supervisor

        expected = {"status": "verified"}
        with (
            mock.patch.object(runpod_supervisor, "result_ready", return_value=True),
            mock.patch.object(runpod_supervisor, "collect", return_value=expected),
            mock.patch.object(runpod_supervisor, "terminate_pod") as terminate,
        ):
            result = runpod_supervisor.supervise(
                pod_id="exact-pod", base_url="https://example.invalid", api_key="secret",
                key=Path("key"), job=Path("job"), output=Path("output"),
                max_total_seconds=60, poll_seconds=1,
            )
        self.assertEqual(result, expected)
        terminate.assert_called_once_with("exact-pod", "secret")

    def test_supervisor_terminates_when_collection_fails(self) -> None:
        from scripts import runpod_supervisor

        with (
            mock.patch.object(runpod_supervisor, "result_ready", return_value=True),
            mock.patch.object(runpod_supervisor, "collect", side_effect=ValueError("bad receipt")),
            mock.patch.object(runpod_supervisor, "terminate_pod") as terminate,
            self.assertRaisesRegex(ValueError, "bad receipt"),
        ):
            runpod_supervisor.supervise(
                pod_id="exact-pod", base_url="https://example.invalid", api_key="secret",
                key=Path("key"), job=Path("job"), output=Path("output"),
                max_total_seconds=60, poll_seconds=1,
            )
        terminate.assert_called_once_with("exact-pod", "secret")

    def test_encrypted_result_round_trip_and_independent_audit(self) -> None:
        from scripts.collect_runpod_result import collect
        from scripts.summarize_receipts import summarize

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            job = root / "job"
            manifest_path = job / "manifest.json"
            raw = build_manifest(
                target_address="0x" + "00" * 20,
                tasks=[fixture_task()],
                wordlist_path=WORDLIST_PATH,
            )
            write_json(manifest_path, raw)
            manifest = Manifest.load(manifest_path, WORDLIST_PATH)
            shard = plan_shards(manifest, manifest.expected_orders)[0]
            plan = job / "plan"
            plan.mkdir()
            filename = f"000000-{shard.shard_id}.json"
            write_json(plan / filename, shard.to_dict())
            write_json(
                plan / "index.json",
                {
                    "schema": "puzzlegpu.plan/v1",
                    "manifest_id": manifest.manifest_id,
                    "target_orders": manifest.expected_orders,
                    "shards": [filename],
                    "expected_orders": manifest.expected_orders,
                },
            )
            receipts = root / "source-receipts"
            atomic_write_receipt(
                receipts,
                build_receipt(
                    manifest_id=manifest.manifest_id,
                    shard_id=shard.shard_id,
                    backend="cuda",
                    status="no_match",
                    enumerated=shard.expected_orders,
                    checksum_valid=1,
                    matches=[],
                    elapsed_seconds=1,
                    engine={},
                ),
            )
            public = root / "public"
            public.mkdir()
            summary = summarize(receipts, "synthetic-canary")
            write_json(public / "summary.json", summary)
            write_json(
                public / "status.json",
                {
                    "schema": "puzzlegpu.runpod-status/v1",
                    "status": "complete",
                    "outcome": "no_match",
                },
            )
            key, cert = root / "key.pem", root / "cert.pem"
            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-days", "1", "-subj", "/CN=test/", "-keyout", str(key),
                    "-out", str(cert),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            archive = root / "receipts.tar"
            with tarfile.open(archive, "w") as tar:
                for path in receipts.glob("*.json"):
                    tar.add(path, arcname=path.name)
            encrypted = public / "receipts.cms"
            subprocess.run(
                [
                    "openssl", "cms", "-encrypt", "-binary", "-aes-256-cbc",
                    "-outform", "DER", "-in", str(archive), "-out", str(encrypted),
                    str(cert),
                ],
                check=True,
            )
            (public / "receipts.cms.sha256").write_text(
                hashlib.sha256(encrypted.read_bytes()).hexdigest() + "\n"
            )
            report = collect(public.as_uri(), key, job, root / "collected")
            self.assertEqual(report["status"], "verified")
            self.assertEqual(report["enumerated"], shard.expected_orders)
            self.assertEqual(report["matches"], 0)
            self.assertNotIn("mnemonic", (public / "summary.json").read_text())


if __name__ == "__main__":
    unittest.main()

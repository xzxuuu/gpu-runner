from __future__ import annotations

import argparse
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import WORDLIST_PATH, write_fixture

from puzzlegpu.cli import _worker_identity, command_run_cpu, load_shards
from puzzlegpu.engine import run_native
from puzzlegpu.receipts import atomic_write_receipt, build_receipt


class CliSafetyTests(unittest.TestCase):
    def test_checksum_only_never_writes_a_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest_path, plan_directory, _ = write_fixture(directory)
            receipts = directory / "receipts"
            args = argparse.Namespace(
                manifest=manifest_path,
                wordlist=WORDLIST_PATH,
                plan=plan_directory,
                receipts=receipts,
                shard=None,
                worker_index=None,
                worker_count=None,
                checksum_only=True,
                max_orders=None,
                success_on_no_match=False,
            )
            self.assertEqual(command_run_cpu(args), 0)
            self.assertFalse(receipts.exists())

    def test_cloud_worker_environment_mapping(self) -> None:
        args = argparse.Namespace(worker_index=None, worker_count=None)
        with patch.dict(
            os.environ,
            {"BATCH_TASK_INDEX": "2", "BATCH_TASK_COUNT": "7"},
            clear=True,
        ):
            self.assertEqual(_worker_identity(args), (2, 7))
        with patch.dict(
            os.environ,
            {"AWS_BATCH_JOB_ARRAY_INDEX": "3", "AWS_BATCH_JOB_ARRAY_SIZE": "8"},
            clear=True,
        ):
            self.assertEqual(_worker_identity(args), (3, 8))
        single = argparse.Namespace(worker_index=None, worker_count=1)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(_worker_identity(single), (0, 1))
        conflicting = argparse.Namespace(worker_index=None, worker_count=7)
        with (
            patch.dict(os.environ, {"AWS_BATCH_JOB_ARRAY_SIZE": "8"}, clear=True),
            self.assertRaisesRegex(ValueError, "conflicts"),
        ):
            _worker_identity(conflicting)

    def test_worker_partition_is_complete_and_disjoint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            shards = load_shards(plan_directory, manifest)
            # The one-shard fixture belongs only to worker zero.
            from puzzlegpu.cli import _select_shards

            self.assertEqual(_select_shards(shards, None, 0, 2), shards)
            self.assertEqual(_select_shards(shards, None, 1, 2), ())

    def test_resume_revalidates_existing_negative_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest_path, plan_directory, manifest = write_fixture(directory)
            shard = load_shards(plan_directory, manifest)[0]
            receipt = build_receipt(
                manifest_id=manifest.manifest_id,
                shard_id=shard.shard_id,
                backend="cpu-reference",
                status="no_match",
                enumerated=shard.expected_orders - 1,
                checksum_valid=0,
                matches=[],
                elapsed_seconds=1.0,
                engine={"test": True},
            )
            receipts = directory / "receipts"
            atomic_write_receipt(receipts, receipt)
            args = argparse.Namespace(
                manifest=manifest_path,
                wordlist=WORDLIST_PATH,
                plan=plan_directory,
                receipts=receipts,
                shard=None,
                worker_index=None,
                worker_count=None,
                checksum_only=False,
                max_orders=None,
                success_on_no_match=True,
            )
            with self.assertRaisesRegex(ValueError, "covered"):
                command_run_cpu(args)


class NativeProtocolTests(unittest.TestCase):
    def _script(self, directory: Path, body: str) -> Path:
        path = directory / "fake-native"
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)
        return path

    def test_no_match_protocol(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            binary = self._script(
                directory,
                "printf 'RESULT\\tno_match\\t6\\t1\\t0.25\\n'\nexit 1\n",
            )
            result = run_native(binary, directory / "unused", device=0, batch_tasks=1, capacity=8)
            self.assertEqual(result.status, "no_match")
            self.assertEqual(result.enumerated, 6)

    def test_malformed_protocol_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            binary = self._script(
                directory,
                "printf 'RESULT\\tno_match\\t6\\n'\nexit 1\n",
            )
            with self.assertRaisesRegex(RuntimeError, "malformed RESULT"):
                run_native(binary, directory / "unused", device=0, batch_tasks=1, capacity=8)

    def test_native_protocol_rejects_unexpected_or_noncanonical_records(self) -> None:
        cases = (
            (
                "printf 'debug on stdout\\nRESULT\\tno_match\\t6\\t1\\t0.1\\n'\nexit 1\n",
                "unexpected",
            ),
            ("printf 'RESULT\\tno_match\\t+6\\t1\\t0.1\\n'\nexit 1\n", "invalid counters"),
            (
                "printf 'RESULT\\tmatch\\t1\\t1\\t0.1\\nMATCH\\ttask_000000000000000000000000\\t0\\t00000000000000000000000000000000\\t0000000000000000000000000000000000000000\\n'\nexit 0\n",
                "MATCH after RESULT",
            ),
        )
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for body, message in cases:
                binary = self._script(directory, body)
                with self.subTest(message=message), self.assertRaisesRegex(RuntimeError, message):
                    run_native(
                        binary,
                        directory / "unused",
                        device=0,
                        batch_tasks=1,
                        capacity=8,
                    )


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import contextlib
import importlib.util
import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import ROOT, WORDLIST_PATH, fixture_task, unique_vector

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import load_shards
from puzzlegpu.cloud_runner import run_cloud_worker
from puzzlegpu.enumeration import candidate_at_native_rank, candidate_count, iter_candidates
from puzzlegpu.model import Manifest, build_manifest, write_json
from puzzlegpu.planner import plan_shards
from puzzlegpu.receipts import atomic_write_receipt, build_receipt


def plan(path, manifest, target=6):
    shards = plan_shards(manifest, target)
    names = []
    for shard in shards:
        name = f"{shard.index:06d}-{shard.shard_id}.json"
        write_json(path / name, shard.to_dict())
        names.append(name)
    write_json(
        path / "index.json",
        {
            "schema": "puzzlegpu.plan/v1",
            "manifest_id": manifest.manifest_id,
            "target_orders": target,
            "shards": names,
            "expected_orders": manifest.expected_orders,
        },
    )
    return shards


def verifier():
    spec = importlib.util.spec_from_file_location(
        "verify_acceptance", ROOT / "scripts/verify_acceptance.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify_acceptance


class RepairTests(unittest.TestCase):
    def test_count_shortcut_matches_explicit_multisets(self):
        # Enumerate independent positional assignments, with and without repeats.
        for moving in itertools.product(("about", "above", "absent"), repeat=4):
            words = ("abandon",) * 8 + moving
            anchors = dict.fromkeys(range(1, 9), "abandon")
            for rules in ({}, {"about": (9,)}, {"about": (1,)}):
                self.assertEqual(
                    candidate_count(words, anchors, rules),
                    len(set(iter_candidates(words, anchors, rules))),
                )

    def test_cloud_initializes_once_and_resumes_without_native(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tasks = [dict(fixture_task(), label=f"task-{i}") for i in range(3)]
            raw = build_manifest(
                target_address="0x" + "00" * 20, tasks=tasks, wordlist_path=WORDLIST_PATH
            )
            mp = root / "manifest.json"
            write_json(mp, raw)
            manifest = Manifest.load(mp, WORDLIST_PATH)
            plan(root / "plan", manifest)
            archive = root / "job.zip"
            bundle = create_bundle(mp, root / "plan", WORDLIST_PATH, archive)
            native = root / "native"
            native.write_text("#!/bin/sh\nprintf 'RESULT\\tno_match\\t6\\t1\\t0.01\\n'\nexit 1\n")
            native.chmod(0o755)
            args = {
                "bundle_uri": str(archive),
                "bundle_sha256": bundle["archive_sha256"],
                "receipts_uri": str(root / "remote"),
                "wordlist": WORDLIST_PATH,
                "native": native,
                "device": 0,
                "batch_tasks": 1,
                "capacity": 8,
                "worker_index": 0,
                "worker_count": 1,
            }

            # Executor must not reload the manifest or plan for each shard.
            from puzzlegpu.cli import CudaExecutor

            calls = []
            original = CudaExecutor.execute

            def execute(executor, shard):
                calls.append(id(executor))
                return original(executor, shard)

            log = io.StringIO()
            with (
                patch.object(CudaExecutor, "execute", execute),
                patch("puzzlegpu.cli.load_shards", wraps=load_shards) as loads,
                patch(
                    "puzzlegpu.cli.file_sha256",
                    wraps=__import__("puzzlegpu.cli", fromlist=["file_sha256"]).file_sha256,
                ) as hashes,
                contextlib.redirect_stdout(log),
            ):
                self.assertFalse(run_cloud_worker(**args))
            self.assertEqual(len(calls), 3)
            self.assertEqual(len(set(calls)), 1)
            self.assertEqual(loads.call_count, 1)  # worker initialization only
            self.assertEqual(hashes.call_count, 1)
            summary = json.loads(log.getvalue().splitlines()[-1])
            self.assertEqual(summary["executed_orders"], 18)
            self.assertEqual(summary["executed_shards"], 3)
            self.assertGreater(summary["worker_wall_seconds"], 0)
            native.unlink()
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                self.assertFalse(run_cloud_worker(**args))
            summary = json.loads(log.getvalue().splitlines()[-1])
            self.assertEqual(summary["executed_orders"], 0)
            self.assertEqual(summary["resumed_shards"], 3)

    def test_acceptance_requires_exact_planted_hit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entropy, words, address = unique_vector()
            task = fixture_task()
            rank = next(
                i
                for i in range(6)
                if candidate_at_native_rank(
                    tuple(task["words"]), {int(k): v for k, v in task["anchors"].items()}, {}, i
                )
                == words
            )
            write_json(
                root / "fixtures/fixture.json",
                {
                    "entropy": entropy.hex(),
                    "mnemonic": " ".join(words),
                    "address": address,
                    "native_rank": rank,
                    "boundary_entropy": entropy.hex(),
                    "boundary_mnemonic": " ".join(words),
                    "boundary_address": address,
                    "boundary_native_rank": rank,
                    "boundary_task_index": 19,
                },
            )
            stored = {}
            for name, case, backend in (
                ("cpu-negative", "negative", "cpu-reference"),
                ("cuda-negative", "negative", "cuda"),
                ("cuda-planted", "planted", "cuda"),
                ("cuda-planted-boundary", "planted-boundary", "cuda"),
            ):
                tasks = (
                    [dict(task, label=f"boundary-{index:02d}") for index in range(20)]
                    if case == "planted-boundary"
                    else [task]
                )
                raw = build_manifest(
                    target_address=address if case == "planted" else "0x" + "00" * 20,
                    tasks=tasks,
                    wordlist_path=WORDLIST_PATH,
                )
                if case == "planted-boundary":
                    raw = build_manifest(
                        target_address=address,
                        tasks=tasks,
                        wordlist_path=WORDLIST_PATH,
                    )
                mp = root / "fixtures" / case / "manifest.json"
                write_json(mp, raw)
                manifest = Manifest.load(mp, WORDLIST_PATH)
                shard = plan(mp.parent / "plan", manifest, manifest.expected_orders)[0]
                match_task = manifest.tasks[-1] if case == "planted-boundary" else manifest.tasks[0]
                matches = (
                    []
                    if case == "negative"
                    else [
                        {
                            "task_id": match_task.task_id,
                            "mnemonic": " ".join(words),
                            "address": address,
                            "rank": rank,
                            "entropy": entropy.hex(),
                            "cpu_verified": True,
                        }
                    ]
                )
                receipt = build_receipt(
                    manifest_id=manifest.manifest_id,
                    shard_id=shard.shard_id,
                    backend=backend,
                    status="match" if matches else "no_match",
                    enumerated=6,
                    checksum_valid=1,
                    matches=matches,
                    elapsed_seconds=1,
                    engine={},
                )
                stored[name] = atomic_write_receipt(root / name, receipt)
                if case == "planted-boundary":
                    fixture_path = root / "fixtures/fixture.json"
                    fixture = json.loads(fixture_path.read_text())
                    fixture["boundary_task_id"] = match_task.task_id
                    write_json(fixture_path, fixture)
            verify = verifier()
            verify(root)
            path = stored["cuda-planted"]
            correct = json.loads(path.read_text())
            raw = {
                k: correct[k]
                for k in (
                    "manifest_id",
                    "shard_id",
                    "backend",
                    "enumerated",
                    "checksum_valid",
                    "elapsed_seconds",
                    "engine",
                )
            }
            write_json(path, build_receipt(**raw, status="no_match", matches=[]))
            with self.assertRaisesRegex(ValueError, "exactly one match"):
                verify(root)
            write_json(path, correct)
            fp = root / "fixtures/fixture.json"
            fixture = json.loads(fp.read_text())
            fixture["native_rank"] = (rank + 1) % 6
            write_json(fp, fixture)
            with self.assertRaisesRegex(ValueError, "rank mismatch"):
                verify(root)

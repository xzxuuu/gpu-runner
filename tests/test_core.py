from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

from common import WORDLIST_PATH, fixture_task, planted_mnemonic, unique_vector, write_fixture

from puzzlegpu.audit import audit_receipts
from puzzlegpu.cli import _verify_native_matches, load_shards
from puzzlegpu.cpu_backend import run_tasks
from puzzlegpu.crypto import (
    VECTOR_ADDRESS,
    VECTOR_MNEMONIC,
    derive_address,
    parse_derivation_path,
    selftest,
)
from puzzlegpu.enumeration import (
    candidate_at_native_rank,
    candidate_count,
    native_task,
    permutation_at_rank,
    unique_permutations,
)
from puzzlegpu.model import Manifest, SearchTask, build_manifest, load_wordlist
from puzzlegpu.native_format import write_native_batch
from puzzlegpu.receipts import atomic_write_receipt, build_receipt, validate_receipt


class CryptoTests(unittest.TestCase):
    def test_canonical_vector(self) -> None:
        selftest()
        self.assertEqual(derive_address(VECTOR_MNEMONIC), VECTOR_ADDRESS)

    def test_atomic_master_path_is_zero_child_derivation(self) -> None:
        mnemonic = "keen term crouch physical together vital oak predict royal quantum tomorrow chunk"
        self.assertEqual(parse_derivation_path("m"), ())
        self.assertEqual(
            derive_address(mnemonic, "m"),
            "0xfa5e4bb54b4f45841140b2ef03198eba64aba9dd",
        )


class EnumerationTests(unittest.TestCase):
    def test_unique_permutations_with_repeats(self) -> None:
        self.assertEqual(
            list(unique_permutations(("b", "a", "a"))),
            [("a", "a", "b"), ("a", "b", "a"), ("b", "a", "a")],
        )

    def test_native_repeated_occurrences_use_one_canonical_rank(self) -> None:
        words = (
            "dutch", "fog", "parrot", "fiber", "fork", "there",
            "there", "easy", "lake", "sing", "song", "goat",
        )
        anchors = {1: "dutch", 5: "fog", 12: "parrot"}
        native = native_task("repeat-test", words, anchors, {})
        assert native.raw_permutations == math.factorial(9)
        assert native.expected_orders == math.factorial(9) // 2
        candidates = []
        rejected = 0
        for rank in range(native.raw_permutations):
            try:
                candidates.append(candidate_at_native_rank(words, anchors, {}, rank))
            except ValueError as error:
                assert "non-canonical" in str(error)
                rejected += 1
        assert len(candidates) == native.expected_orders
        assert rejected == native.expected_orders
        assert len(set(candidates)) == native.expected_orders

    def test_candidate_count_honors_constraints(self) -> None:
        words = tuple(["abandon"] * 11 + ["about"])
        anchors = {1: "about"}
        forbidden = {"abandon": (2,)}
        self.assertEqual(candidate_count(words, anchors, forbidden), 0)

    def test_factoradic_rank_round_trip(self) -> None:
        task = fixture_task()
        words = tuple(task["words"])
        anchors = {int(key): value for key, value in task["anchors"].items()}
        seen = {
            candidate_at_native_rank(words, anchors, {}, rank)
            for rank in range(math.factorial(3))
        }
        expected = {
            tuple(list(words[:9]) + list(permutation))
            for permutation in unique_permutations(words[9:])
        }
        self.assertEqual(seen, expected)
        self.assertEqual(permutation_at_rank(("c", "a", "b"), 0), ("a", "b", "c"))


class ManifestAndPlanTests(unittest.TestCase):
    def test_round_trip_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest_path, plan_directory, manifest = write_fixture(directory)
            self.assertEqual(manifest.expected_orders, 6)
            self.assertEqual(len(load_shards(plan_directory, manifest)), 1)

            raw = json.loads(manifest_path.read_text())
            raw["metadata"]["tampered"] = True
            manifest_path.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError, "manifest_id mismatch"):
                Manifest.load(manifest_path, WORDLIST_PATH)

    def test_plan_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            index = json.loads((plan_directory / "index.json").read_text())
            shard_path = plan_directory / index["shards"][0]
            shard = json.loads(shard_path.read_text())
            shard["expected_orders"] += 1
            shard_path.write_text(json.dumps(shard))
            with self.assertRaisesRegex(ValueError, "expected_orders"):
                load_shards(plan_directory, manifest)

    def test_plan_rejects_numeric_type_coercion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            index = json.loads((plan_directory / "index.json").read_text())
            shard_path = plan_directory / index["shards"][0]
            shard = json.loads(shard_path.read_text())
            shard["index"] = 0.0
            shard_path.write_text(json.dumps(shard))
            with self.assertRaisesRegex(ValueError, "index must be"):
                load_shards(plan_directory, manifest)

    def test_contradictory_anchor_is_rejected(self) -> None:
        wordset = frozenset(load_wordlist(WORDLIST_PATH))
        raw = fixture_task()
        raw["forbidden_positions"] = {raw["words"][0]: [1]}
        with self.assertRaisesRegex(ValueError, "contradicts"):
            SearchTask.from_dict(raw, wordset)

    def test_bad_target_rejected_at_build_time(self) -> None:
        with self.assertRaisesRegex(ValueError, "target address"):
            build_manifest(
                target_address="not-an-address",
                tasks=[fixture_task()],
                wordlist_path=WORDLIST_PATH,
            )

    def test_assumption_lattice_metadata_is_validated_and_hashed(self) -> None:
        valid = {
            "assumption_lattice": {
                "registry_path": "new/analysis/assumption-lattice.json",
                "registry_sha256": "a" * 64,
                "assumption_ids": ["H-HOTZ-ORDER-BOTH-EXPANDED"],
            }
        }
        first = build_manifest(
            target_address="0x0000000000000000000000000000000000000000",
            tasks=[fixture_task()], wordlist_path=WORDLIST_PATH, metadata=valid,
        )
        changed = json.loads(json.dumps(valid))
        changed["assumption_lattice"]["assumption_ids"] = ["H-NEW-OR1"]
        second = build_manifest(
            target_address="0x0000000000000000000000000000000000000000",
            tasks=[fixture_task()], wordlist_path=WORDLIST_PATH, metadata=changed,
        )
        self.assertNotEqual(first["manifest_id"], second["manifest_id"])
        invalid = json.loads(json.dumps(valid))
        invalid["assumption_lattice"]["registry_sha256"] = "not-a-hash"
        with self.assertRaisesRegex(ValueError, "registry_sha256"):
            build_manifest(
                target_address="0x0000000000000000000000000000000000000000",
                tasks=[fixture_task()], wordlist_path=WORDLIST_PATH, metadata=invalid,
            )


class ExecutionAndReceiptTests(unittest.TestCase):
    def test_cpu_finds_planted_candidate_and_audit_accepts_it(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            words = load_wordlist(WORDLIST_PATH)
            indices = {word: index for index, word in enumerate(words)}
            result = run_tasks(manifest, manifest.tasks, indices)
            self.assertEqual(result.enumerated, manifest.expected_orders)
            self.assertEqual(len(result.matches), 1)
            self.assertEqual(result.matches[0]["mnemonic"], planted_mnemonic())

            shards = load_shards(plan_directory, manifest)
            receipt = build_receipt(
                manifest_id=manifest.manifest_id,
                shard_id=shards[0].shard_id,
                backend="cpu-reference",
                status="match",
                enumerated=result.enumerated,
                checksum_valid=result.checksum_valid,
                matches=list(result.matches),
                elapsed_seconds=result.elapsed_seconds,
                engine={"test": True},
            )
            receipts = directory / "receipts"
            atomic_write_receipt(receipts, receipt)
            audit = audit_receipts(manifest, shards, receipts)
            self.assertEqual(audit.pending_shards, 0)
            self.assertEqual(audit.matches, 1)

    def test_atomic_receipt_is_idempotent_but_rejects_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            shard = load_shards(plan_directory, manifest)[0]
            base = {
                "manifest_id": manifest.manifest_id,
                "shard_id": shard.shard_id,
                "backend": "cpu-reference",
                "status": "no_match",
                "enumerated": shard.expected_orders,
                "checksum_valid": 0,
                "matches": [],
                "engine": {"test": True},
            }
            first = build_receipt(**base, elapsed_seconds=1.0)
            second = build_receipt(**base, elapsed_seconds=2.0)
            atomic_write_receipt(directory / "receipts", first)
            atomic_write_receipt(directory / "receipts", second)
            conflicting = build_receipt(
                **{**base, "checksum_valid": 1}, elapsed_seconds=3.0
            )
            with self.assertRaises(FileExistsError):
                atomic_write_receipt(directory / "receipts", conflicting)

    def test_receipt_rejects_extension_fields(self) -> None:
        receipt = build_receipt(
            manifest_id="manifest_" + "0" * 24,
            shard_id="shard_" + "0" * 24,
            backend="cpu-reference",
            status="no_match",
            enumerated=1,
            checksum_valid=0,
            matches=[],
            elapsed_seconds=1.0,
            engine={"test": True},
        )
        receipt["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "exactly the v1 fields"):
            validate_receipt(receipt)

    def test_native_match_requires_exact_rank_and_cpu_derivation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, _, manifest = write_fixture(directory)
            entropy, expected_words, address = unique_vector()
            task = manifest.tasks[0]
            rank = next(
                rank
                for rank in range(6)
                if candidate_at_native_rank(
                    task.words, task.anchors, task.forbidden_positions, rank
                ) == expected_words
            )
            item = ({
                "task_id": task.task_id,
                "rank": rank,
                "entropy": entropy.hex(),
                "address": address,
            },)
            verified = _verify_native_matches(
                item, manifest, load_wordlist(WORDLIST_PATH)
            )
            self.assertTrue(verified[0]["cpu_verified"])
            bad = ({**item[0], "rank": (rank + 1) % 6},)
            with self.assertRaisesRegex(RuntimeError, "rank and entropy disagree"):
                _verify_native_matches(bad, manifest, load_wordlist(WORDLIST_PATH))

    def test_cuda_receipt_audit_reconstructs_rank_and_entropy(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            shard = load_shards(plan_directory, manifest)[0]
            entropy, expected_words, address = unique_vector()
            task = manifest.tasks[0]
            rank = next(
                candidate_rank
                for candidate_rank in range(6)
                if candidate_at_native_rank(
                    task.words,
                    task.anchors,
                    task.forbidden_positions,
                    candidate_rank,
                )
                == expected_words
            )
            match = {
                "task_id": task.task_id,
                "rank": (rank + 1) % 6,
                "entropy": entropy.hex(),
                "address": address,
                "mnemonic": " ".join(expected_words),
                "cpu_verified": True,
            }
            receipt = build_receipt(
                manifest_id=manifest.manifest_id,
                shard_id=shard.shard_id,
                backend="cuda",
                status="match",
                enumerated=1,
                checksum_valid=1,
                matches=[match],
                elapsed_seconds=1.0,
                engine={"test": True},
            )
            atomic_write_receipt(directory / "receipts", receipt)
            with self.assertRaisesRegex(ValueError, "rank disagrees"):
                audit_receipts(
                    manifest,
                    (shard,),
                    directory / "receipts",
                    wordlist=load_wordlist(WORDLIST_PATH),
                )

    def test_non_default_derivation_path_is_manifest_bound_and_cpu_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = "m/44'/60'/0'/0/1"
            _, plan_directory, manifest = write_fixture(
                directory, derivation_path=path
            )
            self.assertEqual(manifest.derivation_path, path)
            self.assertEqual(
                parse_derivation_path(path),
                (2147483692, 2147483708, 2147483648, 0, 1),
            )
            words = load_wordlist(WORDLIST_PATH)
            result = run_tasks(
                manifest,
                manifest.tasks,
                {word: index for index, word in enumerate(words)},
            )
            self.assertEqual(len(result.matches), 1)
            shard = load_shards(plan_directory, manifest)[0]
            output = directory / "index-one.pgbatch"
            write_native_batch(
                output,
                manifest,
                shard,
                manifest.tasks,
                {word: index for index, word in enumerate(words)},
            )
            self.assertEqual(
                output.read_text().splitlines()[0].split("\t")[6],
                path,
            )

    def test_native_batch_has_audited_coverage_header(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, plan_directory, manifest = write_fixture(directory)
            shard = load_shards(plan_directory, manifest)[0]
            words = load_wordlist(WORDLIST_PATH)
            output = directory / "batch.pgbatch"
            write_native_batch(
                output,
                manifest,
                shard,
                manifest.tasks,
                {word: index for index, word in enumerate(words)},
            )
            lines = output.read_text().splitlines()
            header = lines[0].split("\t")
            self.assertEqual(header[1], "3")
            self.assertEqual(header[5], "6")
            self.assertEqual(header[6], "m/44'/60'/0'/0/0")
            self.assertEqual(lines[1].split("\t")[3], "6")


if __name__ == "__main__":
    unittest.main()

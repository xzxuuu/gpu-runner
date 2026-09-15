from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from common import WORDLIST_PATH, unique_vector, write_fixture

from puzzlegpu.cli import _verify_native_matches
from puzzlegpu.crypto import derive_address
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json

PATHS = (
    "m/44'/60'/1'/0/0",
    "m/44'/60'/0'/1/0",
    "m/44'/60'/0'/0/2",
    "m/44'/60'/0'/0/3",
)


class MultiPathTests(unittest.TestCase):
    def test_manifest_binds_ordered_unique_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            _, _, source = write_fixture(directory / "source")
            raw = build_manifest(
                target_address=source.target_address,
                tasks=[task.to_dict() for task in source.tasks],
                wordlist_path=WORDLIST_PATH,
                derivation_paths=PATHS,
            )
            path = directory / "manifest.json"
            write_json(path, raw)
            loaded = Manifest.load(path, WORDLIST_PATH)
            self.assertEqual(loaded.derivation_paths, PATHS)

            raw["target"]["derivation_paths"] = [PATHS[0], PATHS[0]]
            raw.pop("manifest_id")
            from puzzlegpu.canonical import content_id
            raw["manifest_id"] = content_id("manifest", raw)
            write_json(path, raw)
            with self.assertRaisesRegex(ValueError, "unique"):
                Manifest.load(path, WORDLIST_PATH)

    def test_cpu_verifier_requires_and_reconstructs_exact_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            entropy, words, _ = unique_vector()
            task = {
                "family": "multi-path-test",
                "label": "planted",
                "words": list(words),
                "anchors": {str(i): words[i - 1] for i in (1, 5, 12)},
                "forbidden_positions": {},
            }
            target_path = PATHS[3]
            raw = build_manifest(
                target_address=derive_address(" ".join(words), target_path),
                tasks=[task],
                wordlist_path=WORDLIST_PATH,
                derivation_paths=PATHS,
            )
            manifest_path = directory / "manifest.json"
            write_json(manifest_path, raw)
            manifest = Manifest.load(manifest_path, WORDLIST_PATH)
            from puzzlegpu.enumeration import candidate_at_native_rank
            rank = next(
                i for i in range(362880)
                if candidate_at_native_rank(
                    manifest.tasks[0].words,
                    manifest.tasks[0].anchors,
                    manifest.tasks[0].forbidden_positions,
                    i,
                ) == words
            )
            item = ({
                "task_id": manifest.tasks[0].task_id,
                "rank": rank,
                "entropy": entropy.hex(),
                "address": manifest.target_address,
                "derivation_path": target_path,
            },)
            verified = _verify_native_matches(item, manifest, load_wordlist(WORDLIST_PATH))
            self.assertEqual(verified[0]["derivation_path"], target_path)
            with self.assertRaisesRegex(RuntimeError, "outside the manifest"):
                _verify_native_matches(
                    ({**item[0], "derivation_path": "m/44'/60'/9'/0/0"},),
                    manifest,
                    load_wordlist(WORDLIST_PATH),
                )


if __name__ == "__main__":
    unittest.main()

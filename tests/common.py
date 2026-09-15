from __future__ import annotations

import hashlib
from pathlib import Path

from puzzlegpu.crypto import derive_address, entropy_to_indices, entropy_to_mnemonic
from puzzlegpu.model import Manifest, build_manifest, load_wordlist, write_json
from puzzlegpu.planner import plan_shards

ROOT = Path(__file__).resolve().parents[1]
WORDLIST_PATH = ROOT / "assets" / "bip39-english.txt"


def unique_vector() -> tuple[bytes, tuple[str, ...], str]:
    wordlist = load_wordlist(WORDLIST_PATH)
    for counter in range(1, 10_000):
        entropy = hashlib.sha256(f"puzzlegpu-fixture-{counter}".encode()).digest()[:16]
        indices = entropy_to_indices(entropy)
        if len(set(indices)) == 12:
            words = tuple(wordlist[index] for index in indices)
            mnemonic = " ".join(words)
            return entropy, words, derive_address(mnemonic)
    raise AssertionError("failed to find a deterministic unique-word BIP39 vector")


def fixture_task() -> dict[str, object]:
    _, words, _ = unique_vector()
    return {
        "family": "acceptance",
        "label": "planted-three-word-permutation",
        "words": list(words),
        "anchors": {str(position): words[position - 1] for position in range(1, 10)},
        "forbidden_positions": {},
    }


def write_fixture(
    directory: Path,
    *,
    target: str | None = None,
    derivation_path: str = "m/44'/60'/0'/0/0",
) -> tuple[Path, Path, Manifest]:
    _, words, planted_target = unique_vector()
    if target is None and derivation_path != "m/44'/60'/0'/0/0":
        planted_target = derive_address(" ".join(words), derivation_path)
    raw = build_manifest(
        target_address=target or planted_target,
        tasks=[fixture_task()],
        wordlist_path=WORDLIST_PATH,
        metadata={"fixture": True},
        derivation_path=derivation_path,
    )
    manifest_path = directory / "manifest.json"
    write_json(manifest_path, raw)
    manifest = Manifest.load(manifest_path, WORDLIST_PATH)
    plan_directory = directory / "plan"
    plan_directory.mkdir()
    shards = plan_shards(manifest, 100)
    filenames: list[str] = []
    for shard in shards:
        filename = f"{shard.index:06d}-{shard.shard_id}.json"
        write_json(plan_directory / filename, shard.to_dict())
        filenames.append(filename)
    write_json(plan_directory / "index.json", {
        "schema": "puzzlegpu.plan/v1",
        "manifest_id": manifest.manifest_id,
        "target_orders": 100,
        "shards": filenames,
        "expected_orders": manifest.expected_orders,
    })
    return manifest_path, plan_directory, manifest


def planted_mnemonic() -> str:
    entropy, _, _ = unique_vector()
    return entropy_to_mnemonic(entropy, load_wordlist(WORDLIST_PATH))

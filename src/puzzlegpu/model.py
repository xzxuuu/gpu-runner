from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import canonical_json_bytes, content_id, sha256_hex, without_keys
from .enumeration import candidate_count

SCHEMA = "puzzlegpu.manifest/v1"
ETH_ADDRESS = re.compile(r"^0x[0-9a-f]{40}$")
DEFAULT_PATH = "m/44'/60'/0'/0/0"
ETHEREUM_BIP44_PATH = re.compile(r"^m/44'/60'/(?:0|[1-9][0-9]*)'/(?:0|[1-9][0-9]*)/(?:0|[1-9][0-9]*)$")
ASSUMPTION_ID = re.compile(r"^H-[A-Z0-9]+(?:-[A-Z0-9]+)*$")


def load_wordlist(path: Path) -> tuple[str, ...]:
    words = tuple(line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    if len(words) != 2048 or len(set(words)) != 2048:
        raise ValueError("wordlist must contain exactly 2,048 unique words")
    return words


def validate_manifest_metadata(metadata: dict[str, Any]) -> None:
    """Validate the optional, content-addressed assumption-lattice link."""

    linkage = metadata.get("assumption_lattice")
    if linkage is None:
        return
    if not isinstance(linkage, dict) or set(linkage) != {
        "registry_path", "registry_sha256", "assumption_ids"
    }:
        raise ValueError(
            "metadata assumption_lattice must contain exactly registry_path, "
            "registry_sha256, and assumption_ids"
        )
    if not isinstance(linkage["registry_path"], str) or not linkage["registry_path"]:
        raise ValueError("assumption registry_path must be a non-empty string")
    digest = linkage["registry_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("assumption registry_sha256 must be lowercase SHA-256")
    ids = linkage["assumption_ids"]
    if not isinstance(ids, list) or not ids or not all(
        isinstance(item, str) and ASSUMPTION_ID.fullmatch(item) for item in ids
    ):
        raise ValueError("assumption_ids must be a non-empty array of canonical IDs")
    if len(ids) != len(set(ids)):
        raise ValueError("assumption_ids must not contain duplicates")


@dataclass(frozen=True)
class SearchTask:
    task_id: str
    source_task_id: str | None
    family: str
    label: str
    words: tuple[str, ...]
    anchors: dict[int, str]
    forbidden_positions: dict[str, tuple[int, ...]]
    expected_orders: int

    @classmethod
    def from_dict(cls, raw: dict[str, Any], wordset: frozenset[str]) -> SearchTask:
        if not isinstance(raw, dict):
            raise ValueError("task must be an object")
        allowed_keys = {
            "task_id",
            "source_task_id",
            "family",
            "label",
            "words",
            "anchors",
            "forbidden_positions",
            "expected_orders",
        }
        unknown_keys = sorted(set(raw) - allowed_keys)
        if unknown_keys:
            raise ValueError(f"unsupported task field: {unknown_keys[0]}")
        family = raw.get("family")
        label = raw.get("label")
        if not isinstance(family, str) or not family.strip():
            raise ValueError("task family must be a non-empty string")
        if not isinstance(label, str) or not label.strip():
            raise ValueError("task label must be a non-empty string")
        words_raw = raw.get("words")
        if not isinstance(words_raw, list):
            raise ValueError("task words must be an array")
        words = tuple(words_raw)
        if len(words) != 12:
            raise ValueError("each task must contain exactly 12 word occurrences")
        if not all(isinstance(word, str) for word in words):
            raise ValueError("task words must be strings")
        unknown = sorted(set(words) - wordset)
        if unknown:
            raise ValueError(f"task contains non-BIP39 words: {unknown}")
        anchors_raw = raw.get("anchors", {})
        if not isinstance(anchors_raw, dict):
            raise ValueError("task anchors must be an object")
        anchors: dict[int, str] = {}
        for raw_position, word in anchors_raw.items():
            if isinstance(raw_position, bool):
                raise ValueError("anchor keys must be integer positions")
            if isinstance(raw_position, int):
                position = raw_position
            elif isinstance(raw_position, str) and re.fullmatch(
                r"(?:[1-9]|1[0-2])", raw_position
            ):
                position = int(raw_position)
            else:
                raise ValueError("anchor keys must use canonical decimal positions")
            if position in anchors:
                raise ValueError(f"duplicate anchor position {position}")
            anchors[position] = word
        if any(position < 1 or position > 12 for position in anchors):
            raise ValueError("anchor positions must be in 1..12")
        if not all(isinstance(word, str) for word in anchors.values()):
            raise ValueError("anchor words must be strings")
        forbidden_raw = raw.get("forbidden_positions", {})
        if not isinstance(forbidden_raw, dict):
            raise ValueError("task forbidden_positions must be an object")
        forbidden: dict[str, tuple[int, ...]] = {}
        try:
            for word, positions in forbidden_raw.items():
                if not isinstance(word, str) or not isinstance(positions, list):
                    raise ValueError("forbidden-position rules must map words to arrays")
                if any(isinstance(position, bool) or not isinstance(position, int) for position in positions):
                    raise ValueError("forbidden positions must be integer arrays")
                forbidden[word] = tuple(sorted(int(position) for position in positions))
        except (TypeError, ValueError) as exc:
            raise ValueError("forbidden positions must be integer arrays") from exc
        unknown_forbidden = sorted(set(forbidden) - set(words))
        if unknown_forbidden:
            raise ValueError(
                f"forbidden-position rules reference words absent from the task: "
                f"{unknown_forbidden}"
            )
        if any(position < 1 or position > 12 for positions in forbidden.values() for position in positions):
            raise ValueError("forbidden positions must be in 1..12")
        if any(len(positions) != len(set(positions)) for positions in forbidden.values()):
            raise ValueError("forbidden-position lists must not contain duplicates")
        for position, word in anchors.items():
            if position in forbidden.get(word, ()):
                raise ValueError(
                    f"anchor {word!r}@{position} contradicts its forbidden-position rule"
                )
        expected = candidate_count(words, anchors, forbidden)
        if expected <= 0:
            raise ValueError("task constraints produce no candidate orders")
        supplied_expected = raw.get("expected_orders", expected)
        if isinstance(supplied_expected, bool) or not isinstance(supplied_expected, int):
            raise ValueError("expected_orders must be an integer")
        if supplied_expected != expected:
            raise ValueError(f"expected_orders mismatch for {raw.get('task_id', '<unknown>')}")
        identity = {
            "family": family,
            "label": label,
            "words": list(words),
            "anchors": {str(key): value for key, value in sorted(anchors.items())},
            "forbidden_positions": {key: list(value) for key, value in sorted(forbidden.items())},
        }
        computed_id = content_id("task", identity)
        task_id = raw.get("task_id", computed_id)
        if task_id != computed_id:
            raise ValueError(f"task_id mismatch: supplied {task_id}, computed {computed_id}")
        source_task_id = raw.get("source_task_id")
        if source_task_id is not None and not isinstance(source_task_id, str):
            raise ValueError("source_task_id must be a string when present")
        return cls(
            task_id=task_id,
            source_task_id=source_task_id,
            family=family,
            label=label,
            words=words,
            anchors=anchors,
            forbidden_positions=forbidden,
            expected_orders=expected,
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "task_id": self.task_id,
            "family": self.family,
            "label": self.label,
            "words": list(self.words),
            "anchors": {str(key): value for key, value in sorted(self.anchors.items())},
            "forbidden_positions": {
                key: list(value) for key, value in sorted(self.forbidden_positions.items())
            },
            "expected_orders": self.expected_orders,
        }
        if self.source_task_id:
            result["source_task_id"] = self.source_task_id
        return result


@dataclass(frozen=True)
class Manifest:
    manifest_id: str
    target_address: str
    derivation_paths: tuple[str, ...]
    passphrase: str
    wordlist_sha256: str
    tasks: tuple[SearchTask, ...]
    metadata: dict[str, Any]

    @classmethod
    def load(cls, path: Path, wordlist_path: Path) -> Manifest:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("manifest must be a JSON object")
        allowed_keys = {"manifest_id", "schema", "target", "wordlist", "tasks", "metadata"}
        unknown_keys = sorted(set(raw) - allowed_keys)
        if unknown_keys:
            raise ValueError(f"unsupported manifest field: {unknown_keys[0]}")
        if raw.get("schema") != SCHEMA:
            raise ValueError(f"unsupported schema {raw.get('schema')!r}")
        body = without_keys(raw, "manifest_id")
        computed_manifest_id = content_id("manifest", body)
        if raw.get("manifest_id") != computed_manifest_id:
            raise ValueError(
                f"manifest_id mismatch: supplied {raw.get('manifest_id')}, "
                f"computed {computed_manifest_id}"
            )
        target = raw.get("target")
        if not isinstance(target, dict):
            raise ValueError("manifest target must be an object")
        single_target_keys = {"network", "address", "derivation_path", "passphrase"}
        multi_target_keys = {"network", "address", "derivation_paths", "passphrase"}
        if set(target) not in {frozenset(single_target_keys), frozenset(multi_target_keys)}:
            raise ValueError(
                "manifest target must contain exactly one derivation_path or derivation_paths"
            )
        supplied_address = target.get("address")
        if not isinstance(supplied_address, str):
            raise ValueError("target address must be a string")
        address = supplied_address.lower()
        if not ETH_ADDRESS.fullmatch(address):
            raise ValueError("target address must be lowercase 0x + 40 hex digits")
        if supplied_address != address:
            raise ValueError("target address must use canonical lowercase hexadecimal")
        if target.get("network") != "ethereum-mainnet":
            raise ValueError("CUDA v1 supports only ethereum-mainnet")
        raw_paths = (
            [target["derivation_path"]]
            if "derivation_path" in target
            else target["derivation_paths"]
        )
        if (
            not isinstance(raw_paths, list)
            or not 1 <= len(raw_paths) <= 16
            or not all(isinstance(path, str) for path in raw_paths)
            or len(raw_paths) != len(set(raw_paths))
        ):
            raise ValueError("derivation paths must be 1..16 unique canonical strings")
        from .crypto import parse_derivation_path
        for path_value in raw_paths:
            if path_value != "m" and not ETHEREUM_BIP44_PATH.fullmatch(path_value):
                raise ValueError(
                    "CUDA supports the Atomic Ethereum master path m or canonical "
                    "Ethereum BIP44 paths m/44'/60'/account'/change/index"
                )
            parse_derivation_path(path_value)
        passphrase = target.get("passphrase", "")
        if passphrase != "":
            raise ValueError("CUDA v1 supports only an empty BIP39 passphrase")
        wordlist_bytes = wordlist_path.read_bytes()
        actual_wordlist_hash = sha256_hex(wordlist_bytes)
        wordlist_raw = raw.get("wordlist")
        if not isinstance(wordlist_raw, dict) or set(wordlist_raw) != {"language", "sha256"}:
            raise ValueError("manifest wordlist must contain exactly language and sha256")
        if not isinstance(wordlist_raw.get("sha256"), str):
            raise ValueError("manifest wordlist must contain a SHA-256 string")
        if not re.fullmatch(r"[0-9a-f]{64}", wordlist_raw["sha256"]):
            raise ValueError(
                "manifest wordlist SHA-256 must be 64 lowercase hexadecimal digits"
            )
        if wordlist_raw.get("language") != "english":
            raise ValueError("CUDA v1 supports only the English BIP39 wordlist")
        expected_wordlist_hash = wordlist_raw["sha256"]
        if actual_wordlist_hash != expected_wordlist_hash:
            raise ValueError(
                f"wordlist hash mismatch: {actual_wordlist_hash} != {expected_wordlist_hash}"
            )
        words = load_wordlist(wordlist_path)
        wordset = frozenset(words)
        tasks_raw = raw.get("tasks")
        if not isinstance(tasks_raw, list):
            raise ValueError("manifest tasks must be an array")
        tasks = tuple(SearchTask.from_dict(item, wordset) for item in tasks_raw)
        if not tasks:
            raise ValueError("manifest must contain at least one task")
        ids = [task.task_id for task in tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("manifest contains duplicate task IDs")
        metadata = raw.get("metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("manifest metadata must be an object")
        validate_manifest_metadata(metadata)
        return cls(
            manifest_id=computed_manifest_id,
            target_address=address,
            derivation_paths=tuple(raw_paths),
            passphrase=passphrase,
            wordlist_sha256=expected_wordlist_hash,
            tasks=tasks,
            metadata=dict(metadata),
        )

    @property
    def expected_orders(self) -> int:
        return sum(task.expected_orders for task in self.tasks)

    @property
    def derivation_path(self) -> str:
        if len(self.derivation_paths) != 1:
            raise ValueError("multi-path manifest has no singular derivation_path")
        return self.derivation_paths[0]


def build_manifest(
    *,
    target_address: str,
    tasks: list[dict[str, Any]],
    wordlist_path: Path,
    metadata: dict[str, Any] | None = None,
    derivation_path: str = DEFAULT_PATH,
    derivation_paths: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    normalized_address = target_address.lower()
    if not ETH_ADDRESS.fullmatch(normalized_address):
        raise ValueError("target address must be 0x followed by 40 hexadecimal digits")
    wordset = frozenset(load_wordlist(wordlist_path))
    normalized_tasks = [SearchTask.from_dict(task, wordset).to_dict() for task in tasks]
    if derivation_paths is not None and derivation_path != DEFAULT_PATH:
        raise ValueError("choose derivation_path or derivation_paths, not both")
    paths = list(derivation_paths) if derivation_paths is not None else None
    target: dict[str, Any] = {
        "network": "ethereum-mainnet",
        "address": normalized_address,
        "passphrase": "",
    }
    if paths is None:
        target["derivation_path"] = derivation_path
    else:
        target["derivation_paths"] = paths
    body: dict[str, Any] = {
        "schema": SCHEMA,
        "target": target,
        "wordlist": {
            "language": "english",
            "sha256": sha256_hex(wordlist_path.read_bytes()),
        },
        "tasks": normalized_tasks,
        "metadata": metadata or {},
    }
    validate_manifest_metadata(body["metadata"])
    return {"manifest_id": content_id("manifest", body), **body}


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json_bytes(value) + b"\n")

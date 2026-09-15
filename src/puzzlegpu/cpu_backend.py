from __future__ import annotations

import time
from dataclasses import dataclass

from .crypto import checksum_valid_indices, derive_address, selftest
from .enumeration import iter_candidates
from .model import Manifest, SearchTask


@dataclass(frozen=True)
class CpuResult:
    enumerated: int
    checksum_valid: int
    matches: tuple[dict[str, str], ...]
    elapsed_seconds: float


def run_tasks(
    manifest: Manifest,
    tasks: tuple[SearchTask, ...],
    word_indices: dict[str, int],
    *,
    derive: bool = True,
    max_orders: int | None = None,
) -> CpuResult:
    selftest()
    started = time.monotonic()
    enumerated = 0
    valid = 0
    matches: list[dict[str, str]] = []
    for task in tasks:
        for words in iter_candidates(task.words, task.anchors, task.forbidden_positions):
            enumerated += 1
            indices = tuple(word_indices[word] for word in words)
            if checksum_valid_indices(indices):
                valid += 1
                if derive:
                    mnemonic = " ".join(words)
                    for path in manifest.derivation_paths:
                        address = derive_address(mnemonic, path)
                        if address == manifest.target_address:
                            match = {
                                "task_id": task.task_id,
                                "mnemonic": mnemonic,
                                "address": address,
                            }
                            if len(manifest.derivation_paths) > 1:
                                match["derivation_path"] = path
                            matches.append(match)
            if max_orders is not None and enumerated >= max_orders:
                return CpuResult(
                    enumerated=enumerated,
                    checksum_valid=valid,
                    matches=tuple(matches),
                    elapsed_seconds=time.monotonic() - started,
                )
    return CpuResult(
        enumerated=enumerated,
        checksum_valid=valid,
        matches=tuple(matches),
        elapsed_seconds=time.monotonic() - started,
    )

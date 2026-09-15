from __future__ import annotations

import math
from pathlib import Path

from .crypto import parse_derivation_path
from .enumeration import native_task
from .model import Manifest, SearchTask
from .planner import Shard

SENTINEL = 65535


def _csv(values: list[int] | tuple[int, ...]) -> str:
    return ",".join(str(value) for value in values)


def validate_cuda_manifest(manifest: Manifest) -> None:
    """Fail before bundling if any task is outside the CUDA v1 contract."""

    for task in manifest.tasks:
        native_task(
            task.task_id,
            task.words,
            task.anchors,
            task.forbidden_positions,
        )


def write_native_batch(
    path: Path,
    manifest: Manifest,
    shard: Shard,
    tasks: tuple[SearchTask, ...],
    word_indices: dict[str, int],
) -> None:
    expected_ids = set(shard.task_ids)
    actual_ids = {task.task_id for task in tasks}
    if actual_ids != expected_ids:
        raise ValueError("native batch tasks do not match shard task IDs")

    lines = [
        "\t".join(
            (
                "PGBATCH",
                "2",
                manifest.manifest_id,
                shard.shard_id,
                manifest.target_address[2:],
                str(shard.expected_orders),
                _csv(parse_derivation_path(manifest.derivation_path)),
            )
        )
    ]
    for task in tasks:
        native = native_task(
            task.task_id,
            task.words,
            task.anchors,
            task.forbidden_positions,
        )
        fixed = [SENTINEL] * 12
        for position, word in task.anchors.items():
            fixed[position - 1] = word_indices[word]
        moving = list(native.moving_words)
        moving_indices = [word_indices[word] for word in moving]
        allowed_masks: list[int] = []
        for word in moving:
            forbidden = frozenset(task.forbidden_positions.get(word, ()))
            mask = 0
            for position in range(1, 13):
                if fixed[position - 1] == SENTINEL and position not in forbidden:
                    mask |= 1 << (position - 1)
            allowed_masks.append(mask)
        if native.raw_permutations != math.factorial(len(moving)):
            raise AssertionError("raw permutation count invariant failed")
        lines.append(
            "\t".join(
                (
                    "TASK",
                    task.task_id,
                    str(task.expected_orders),
                    str(native.raw_permutations),
                    _csv(fixed),
                    _csv(moving_indices),
                    _csv(allowed_masks),
                )
            )
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="ascii")

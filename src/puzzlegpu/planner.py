from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .canonical import content_id
from .model import Manifest, SearchTask


@dataclass(frozen=True)
class Shard:
    shard_id: str
    manifest_id: str
    index: int
    task_ids: tuple[str, ...]
    expected_orders: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "puzzlegpu.shard/v1",
            "shard_id": self.shard_id,
            "manifest_id": self.manifest_id,
            "index": self.index,
            "task_ids": list(self.task_ids),
            "expected_orders": self.expected_orders,
        }


def plan_shards(manifest: Manifest, target_orders: int) -> tuple[Shard, ...]:
    if target_orders <= 0:
        raise ValueError("target_orders must be positive")
    groups: list[list[SearchTask]] = []
    current: list[SearchTask] = []
    current_orders = 0
    for task in manifest.tasks:
        if current and current_orders + task.expected_orders > target_orders:
            groups.append(current)
            current = []
            current_orders = 0
        current.append(task)
        current_orders += task.expected_orders
    if current:
        groups.append(current)

    shards: list[Shard] = []
    for index, tasks in enumerate(groups):
        identity = {
            "manifest_id": manifest.manifest_id,
            "index": index,
            "task_ids": [task.task_id for task in tasks],
        }
        shards.append(
            Shard(
                shard_id=content_id("shard", identity),
                manifest_id=manifest.manifest_id,
                index=index,
                task_ids=tuple(task.task_id for task in tasks),
                expected_orders=sum(task.expected_orders for task in tasks),
            )
        )
    return tuple(shards)


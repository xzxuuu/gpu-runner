#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
PROJECT = HERE.parents[2]
GPU_RUNNER = HERE.parents[1]
sys.path.insert(0, str(GPU_RUNNER / "src"))
sys.path.insert(0, str(PROJECT / "new" / "tools"))

from search_numeric_selector import (
    TARGET,
    completed_task_ids,
)
from search_numeric_selector import (
    tasks as nsl_tasks,
)

from puzzlegpu.model import build_manifest, write_json


def registry_digest(registry: dict) -> str:
    body = {key: value for key, value in registry.items() if key != "registry_sha256"}
    payload = json.dumps(
        body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--family", choices=("nsl1", "nsl2", "nsl3", "nsl4"), required=True)
    parser.add_argument(
        "--selector",
        choices=("all", "round-winter", "round-no-winter", "winter-no-round"),
        default="all",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--assumption-id",
        action="append",
        default=[],
        help="assumption-lattice hypothesis ID closed by this manifest (repeatable)",
    )
    parser.add_argument(
        "--assumption-registry",
        type=Path,
        default=PROJECT / "new" / "analysis" / "assumption-lattice.json",
    )
    parser.add_argument(
        "--include-completed",
        action="store_true",
        help="include source task IDs already present in the local NSL ledger",
    )
    parser.add_argument(
        "--wordlist",
        type=Path,
        default=GPU_RUNNER / "assets" / "bip39-english.txt",
    )
    args = parser.parse_args()

    without_goat = args.family in {"nsl3", "nsl4"}
    release_lake = args.family in {"nsl2", "nsl4"}
    family_names = {
        "nsl1": "nsl1_pilot39_goat_figure8_lake8",
        "nsl2": "nsl2_pilot39_goat_lake_not8",
        "nsl3": "nsl3_figure8_lake8_without_goat",
        "nsl4": "nsl4_figure8_lake_not8_without_goat",
    }
    source_tasks = nsl_tasks(family_names[args.family], without_goat=without_goat)
    if args.selector == "round-winter":
        source_tasks = [task for task in source_tasks if {"round", "winter"}.issubset(task.words)]
    elif args.selector == "round-no-winter":
        source_tasks = [task for task in source_tasks if "round" in task.words and "winter" not in task.words]
    elif args.selector == "winter-no-round":
        source_tasks = [task for task in source_tasks if "winter" in task.words and "round" not in task.words]

    selected_count = len(source_tasks)
    complete = completed_task_ids()
    if not args.include_completed:
        source_tasks = [task for task in source_tasks if task.task_id not in complete]
    if not source_tasks:
        parser.error("the selected branch has no pending tasks to export")

    anchors = {1: "dutch", 5: "fog", 12: "parrot"}
    if not release_lake:
        anchors[8] = "lake"
    forbidden = {"lake": [8]} if release_lake else {}
    task_dicts = [
        {
            "source_task_id": task.task_id,
            "family": family_names[args.family],
            "label": task.label,
            "words": list(task.words),
            "anchors": {str(position): word for position, word in sorted(anchors.items())},
            "forbidden_positions": forbidden,
        }
        for task in source_tasks
    ]
    metadata = {
        "source": "new/tools/search_numeric_selector.py",
        "family": args.family,
        "selector": args.selector,
        "selected_source_tasks": selected_count,
        "excluded_completed_tasks": selected_count - len(task_dicts),
        "exported_tasks": len(task_dicts),
        "included_completed": args.include_completed,
    }
    if args.assumption_id:
        registry = json.loads(args.assumption_registry.read_text())
        if registry.get("registry_sha256") != registry_digest(registry):
            parser.error("assumption registry has a stale or invalid registry_sha256")
        known = {item["hypothesis_id"] for item in registry.get("hypotheses", [])}
        unknown = sorted(set(args.assumption_id) - known)
        if unknown:
            parser.error(f"unknown assumption ID(s): {', '.join(unknown)}")
        try:
            registry_path = args.assumption_registry.resolve().relative_to(PROJECT).as_posix()
        except ValueError:
            registry_path = str(args.assumption_registry.resolve())
        metadata["assumption_lattice"] = {
            "registry_path": registry_path,
            "registry_sha256": registry["registry_sha256"],
            "assumption_ids": list(dict.fromkeys(args.assumption_id)),
        }
    manifest = build_manifest(
        target_address=TARGET,
        tasks=task_dicts,
        wordlist_path=args.wordlist,
        metadata=metadata,
    )
    write_json(args.output, manifest)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

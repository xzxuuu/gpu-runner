#!/usr/bin/env python3
"""Validate the completed-run ledger and reject already-completed work."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from puzzlegpu.canonical import content_id, without_keys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LEDGER = ROOT / "runs/completed-runs.json"
FIELDS = {
    "run_id",
    "kind",
    "branch",
    "completed_date",
    "manifest_id",
    "plan_id",
    "model_id",
    "assumption_ids",
    "enumerated",
    "checksum_valid",
    "completed_shards",
    "outcome",
    "matches",
    "encrypted_sha256",
}


def validate(ledger: dict[str, Any]) -> None:
    if set(ledger) != {"ledger_id", "schema", "runs"}:
        raise ValueError("completed-run ledger has invalid fields")
    if ledger["schema"] != "puzzlegpu.completed-runs/v1":
        raise ValueError("unsupported completed-run ledger schema")
    if ledger["ledger_id"] != content_id("runledger", without_keys(ledger, "ledger_id")):
        raise ValueError("completed-run ledger hash mismatch")
    runs = ledger["runs"]
    if not isinstance(runs, list) or not runs:
        raise ValueError("completed-run ledger must contain runs")
    ids: dict[str, set[str]] = {
        "run_id": set(),
        "manifest_id": set(),
        "plan_id": set(),
        "model_id": set(),
        "assumption_ids": set(),
    }
    for run in runs:
        if not isinstance(run, dict) or set(run) != FIELDS:
            raise ValueError("completed run has invalid fields")
        expected_id = content_id("run", without_keys(run, "run_id"))
        if run["run_id"] != expected_id:
            raise ValueError(f"completed run hash mismatch: {run['run_id']}")
        if run["run_id"] in ids["run_id"]:
            raise ValueError("duplicate completed run ID")
        ids["run_id"].add(run["run_id"])
        if run["kind"] not in {"canary", "real"} or run["outcome"] not in {
            "match",
            "no_match",
        }:
            raise ValueError("invalid completed run kind/outcome")
        if not re.fullmatch(r"[0-9a-f]{64}", str(run["encrypted_sha256"])):
            raise ValueError("invalid completed run evidence hash")
        for field in ("enumerated", "checksum_valid", "completed_shards", "matches"):
            value = run[field]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"invalid completed run {field}")
        if run["checksum_valid"] > run["enumerated"]:
            raise ValueError("completed run checksum count exceeds enumeration")
        if not isinstance(run["assumption_ids"], list):
            raise ValueError("completed run assumption_ids must be an array")
        for field in ("manifest_id", "plan_id", "model_id"):
            value = run[field]
            if value is not None:
                if value in ids[field]:
                    raise ValueError(f"duplicate completed {field}: {value}")
                ids[field].add(value)
        for value in run["assumption_ids"]:
            if value in ids["assumption_ids"]:
                raise ValueError(f"duplicate completed assumption ID: {value}")
            ids["assumption_ids"].add(value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--reject-manifest")
    parser.add_argument("--reject-plan")
    parser.add_argument("--reject-model")
    parser.add_argument("--reject-assumption")
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text())
    validate(ledger)
    checks = {
        "manifest_id": args.reject_manifest,
        "plan_id": args.reject_plan,
        "model_id": args.reject_model,
        "assumption_ids": args.reject_assumption,
    }
    for field, requested in checks.items():
        if requested is None:
            continue
        duplicate = (
            next(
                (
                    run
                    for run in ledger["runs"]
                    if requested in run[field]
                    if field == "assumption_ids"
                ),
                None,
            )
            if field == "assumption_ids"
            else next((run for run in ledger["runs"] if run[field] == requested), None)
        )
        if duplicate is not None:
            print(
                json.dumps(
                    {
                        "status": "duplicate",
                        "field": field,
                        "value": requested,
                        "run_id": duplicate["run_id"],
                        "completed_date": duplicate["completed_date"],
                    },
                    indent=2,
                )
            )
            return 2
    print(
        json.dumps(
            {
                "status": "clear",
                "ledger_id": ledger["ledger_id"],
                "completed_runs": len(ledger["runs"]),
                "real_runs": sum(run["kind"] == "real" for run in ledger["runs"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

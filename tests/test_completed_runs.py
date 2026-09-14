from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_completed_runs.py"
LEDGER = ROOT / "runs" / "completed-runs.json"


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--ledger", str(LEDGER), *args],
        check=False,
        capture_output=True,
        text=True,
    )


def test_completed_run_ledger_validates() -> None:
    result = run_gate()
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report == {
        "status": "clear",
        "ledger_id": "runledger_200ce8fa5aa9fcfe7d851993",
        "completed_runs": 4,
        "real_runs": 3,
    }


def test_completed_plan_is_rejected() -> None:
    result = run_gate("--reject-plan", "railplan_ebb895a2e3a0ce82c4c7a103")
    assert result.returncode == 2, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "duplicate"
    assert report["run_id"] == "run_702b3cf2b4addfe60323e9d2"


def test_unknown_assumption_is_clear() -> None:
    result = run_gate("--reject-assumption", "H-NOT-YET-RUN")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "clear"

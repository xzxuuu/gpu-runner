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
        "ledger_id": "runledger_2a9a488f9830f69b75bcd057",
        "completed_runs": 18,
        "real_runs": 17,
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


def test_winter_frontier_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_4e1f968117e18dfce001f105")
    assert result.returncode == 2, result.stderr
    report = json.loads(result.stdout)
    assert report["run_id"] == "run_9fc39c8a0bb81ac54af76c0f"


def test_video_channel_visual_spoken_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_52642d14bab47f4942454698")
    assert result.returncode == 2, result.stderr
    report = json.loads(result.stdout)
    assert report["run_id"] == "run_3812a2bc4e0653dd74e9d11c"


def test_video_channel_visual_two_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_df1cb5a8718efb02e1ef2b51")
    assert result.returncode == 2, result.stderr
    report = json.loads(result.stdout)
    assert report["run_id"] == "run_7c38c5cf64fab037fb5350a4"


def test_video_channel_visual_one_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_e90e4e4227a514e4ad7119e3")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["run_id"] == "run_6fd118bbad3c6a4120195e84"


def test_video_channel_spoken_two_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_9a267833308b1ab8c0266a7b")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["run_id"] == "run_51ee4637894873ea5303fb76"


def test_video_channel_spoken_one_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_c61a7498d0abd004db0c89bb")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["run_id"] == "run_74af8bd77e724df8e2247b4b"


def test_finish_hook_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_c8099036d2e26e7a578ce8f9")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["run_id"] == "run_50a204d471de5626ee728fda"


def test_atomic_master_evidence_is_rejected() -> None:
    result = run_gate("--reject-manifest", "manifest_f01d56030a66ff8c262a15f5")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["run_id"] == "run_ba8e629c74206f8b1ff6aefb"

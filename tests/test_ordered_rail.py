from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from puzzlegpu.canonical import content_id
from puzzlegpu.crypto import checksum_valid_indices
from puzzlegpu.model import load_wordlist
from puzzlegpu.ordered_rail import TOTAL_PATHS, decode, model, model_descriptor
from puzzlegpu.rail_runner import SCHEMA, _wordlist_path, audit, load_plan, validate_receipt

REFERENCE = Path(__file__).resolve().parents[2] / "reproducibility/research/ordered_rail.py"


def load_reference():
    spec = importlib.util.spec_from_file_location("ordered_rail_reference", REFERENCE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_model_count_and_boundaries_match_independent_reference() -> None:
    reference = load_reference()
    blogs, videos, patterns, pairs = model()
    descriptor = model_descriptor()
    assert len(blogs) == 4235
    assert len(videos) == 44986
    assert len(patterns) == 126
    assert len(pairs) == 190623
    assert descriptor["counts"]["total_paths"] == TOTAL_PATHS
    for ordinal in (0, 1, 100_000, TOTAL_PATHS // 2, TOTAL_PATHS - 100_001, TOTAL_PATHS - 1):
        assert decode(ordinal) == reference.decode(ordinal)["candidate"]


def exported_job(tmp_path: Path) -> Path:
    job = tmp_path / "job"
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[1] / "scripts/export_ordered_rail.py"),
            str(job),
            "--shards",
            "2",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return job


def test_plan_and_complete_no_match_receipts_are_auditable(tmp_path: Path) -> None:
    job = exported_job(tmp_path)
    plan = load_plan(job)
    receipts = tmp_path / "receipts"
    receipts.mkdir()
    expected_valid = 0
    for shard in plan["shards"]:
        checksum_valid = shard["count"] // 16
        expected_valid += checksum_valid
        body = {
            "schema": SCHEMA,
            "plan_id": plan["plan_id"],
            "model_id": plan["model_id"],
            "shard_id": shard["shard_id"],
            "start": shard["start"],
            "stop": shard["stop"],
            "status": "no_match",
            "enumerated": shard["count"],
            "checksum_valid": checksum_valid,
            "matches": [],
            "elapsed_seconds": 1.0,
            "engine": {"backend": "cuda"},
            "host": {"system": "test", "machine": "test"},
        }
        receipt = {"receipt_id": content_id("railreceipt", body), **body}
        validate_receipt(receipt, plan)
        (receipts / f"{shard['shard_id']}.json").write_text(json.dumps(receipt))
    report = audit(job, receipts)
    assert report["status"] == "no_match"
    assert report["enumerated"] == TOTAL_PATHS
    assert report["checksum_valid"] == expected_valid


def test_plan_rejects_data_tampering(tmp_path: Path) -> None:
    job = exported_job(tmp_path)
    with (job / "rail.tsv").open("a") as output:
        output.write("\n")
    with pytest.raises(ValueError, match="data hash mismatch"):
        load_plan(job)


def test_boundary_acceptance_ordinal_is_checksum_valid() -> None:
    words = load_wordlist(Path(__file__).resolve().parents[1] / "assets/bip39-english.txt")
    word_index = {word: index for index, word in enumerate(words)}
    ordinal = 1_354_268
    assert ordinal > 1_048_576
    assert checksum_valid_indices(tuple(word_index[word] for word in decode(ordinal)))


def test_installed_wordlist_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PUZZLEGPU_ROOT", str(tmp_path / "missing-source-root"))
    assert _wordlist_path().is_file()
    assert "share/puzzlegpu" in _wordlist_path().as_posix()

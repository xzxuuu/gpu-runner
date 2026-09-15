from __future__ import annotations

import hashlib
import math
import re
import resource
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NativeResult:
    status: str
    enumerated: int
    checksum_valid: int
    elapsed_seconds: float
    matches: tuple[dict[str, str | int], ...]
    stdout: str
    stderr: str


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_native(
    binary: Path,
    batch_path: Path,
    *,
    device: int,
    batch_tasks: int,
    capacity: int,
) -> NativeResult:
    command = [
        str(binary),
        "--batch",
        str(batch_path),
        "--device",
        str(device),
        "--batch-tasks",
        str(batch_tasks),
        "--capacity",
        str(capacity),
    ]

    def disable_core_dumps() -> None:
        # A MATCH is private-key-equivalent material. Do not allow the child to
        # leave its entropy, seed, or private-key working set in a core file.
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    completed = subprocess.run(
        command,
        text=True,
        capture_output=True,
        check=False,
        preexec_fn=disable_core_dumps,
    )
    if completed.returncode not in {0, 1}:
        raise RuntimeError(
            f"native engine failed with exit {completed.returncode}:\n{completed.stderr}"
        )
    result_line: list[str] | None = None
    matches: list[dict[str, str | int]] = []
    for line in completed.stdout.splitlines():
        if not line:
            continue
        fields = line.split("\t")
        if fields[0] == "MATCH":
            if result_line is not None:
                raise RuntimeError("native engine emitted MATCH after RESULT")
            if len(fields) != 6:
                raise RuntimeError("native engine emitted malformed MATCH record")
            if not re.fullmatch(r"task_[0-9a-f]{24}", fields[1]):
                raise RuntimeError("native engine emitted invalid MATCH task ID")
            if not re.fullmatch(r"[0-9a-f]{32}", fields[3]):
                raise RuntimeError("native engine emitted invalid MATCH entropy")
            if not re.fullmatch(r"[0-9a-f]{40}", fields[4]):
                raise RuntimeError("native engine emitted invalid MATCH address")
            if not re.fullmatch(r"m(?:/[0-9]+'?){5}", fields[5]) and fields[5] != "m":
                raise RuntimeError("native engine emitted invalid MATCH derivation path")
            if not re.fullmatch(r"(?:0|[1-9][0-9]*)", fields[2]):
                raise RuntimeError("native engine emitted invalid MATCH rank")
            matches.append(
                {
                    "task_id": fields[1],
                    "rank": int(fields[2]),
                    "entropy": fields[3],
                    "address": "0x" + fields[4],
                    "derivation_path": fields[5],
                }
            )
        elif fields[0] == "RESULT":
            if len(fields) != 5:
                raise RuntimeError("native engine emitted malformed RESULT record")
            if result_line is not None:
                raise RuntimeError("native engine emitted multiple RESULT lines")
            result_line = fields
        else:
            raise RuntimeError("native engine emitted an unexpected stdout record")
    if result_line is None:
        raise RuntimeError("native engine emitted no RESULT line")
    status = result_line[1]
    if status not in {"match", "no_match"}:
        raise RuntimeError(f"unknown native result status {status!r}")
    if status == "match" and not matches:
        raise RuntimeError("native engine reported match without MATCH record")
    if status == "no_match" and matches:
        raise RuntimeError("native engine emitted MATCH with no_match result")
    if len(matches) > 1:
        raise RuntimeError("native engine emitted more than one MATCH record")
    if (completed.returncode == 0) != (status == "match"):
        raise RuntimeError("native exit code and result status disagree")
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)", result_line[2]) or not re.fullmatch(
        r"(?:0|[1-9][0-9]*)", result_line[3]
    ):
        raise RuntimeError("native engine emitted invalid counters")
    enumerated = int(result_line[2])
    checksum_valid = int(result_line[3])
    elapsed_seconds = float(result_line[4])
    if enumerated < 0 or checksum_valid < 0 or checksum_valid > enumerated:
        raise RuntimeError("native engine emitted impossible counters")
    if not math.isfinite(elapsed_seconds) or elapsed_seconds < 0:
        raise RuntimeError("native engine emitted invalid elapsed time")
    return NativeResult(
        status=status,
        enumerated=enumerated,
        checksum_valid=checksum_valid,
        elapsed_seconds=elapsed_seconds,
        matches=tuple(matches),
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def run_native_rail(
    binary: Path,
    rail_path: Path,
    *,
    start: int,
    stop: int,
    device: int,
    capacity: int,
) -> NativeResult:
    """Run one ordered-rail interval and strictly parse its native protocol."""
    command = [
        str(binary),
        "--rail",
        str(rail_path),
        "--start",
        str(start),
        "--stop",
        str(stop),
        "--device",
        str(device),
        "--capacity",
        str(capacity),
    ]

    def disable_core_dumps() -> None:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    completed = subprocess.run(
        command,
        text=True,
        capture_output=True,
        check=False,
        preexec_fn=disable_core_dumps,
    )
    if completed.returncode not in {0, 1}:
        raise RuntimeError(
            f"native rail engine failed with exit {completed.returncode}:\n{completed.stderr}"
        )
    result_line: list[str] | None = None
    matches: list[dict[str, str | int]] = []
    for line in completed.stdout.splitlines():
        fields = line.split("\t")
        if fields[0] == "MATCH":
            if result_line is not None or len(fields) != 5 or fields[1] != "rail":
                raise RuntimeError("native rail engine emitted malformed MATCH record")
            if not re.fullmatch(r"(?:0|[1-9][0-9]*)", fields[2]):
                raise RuntimeError("native rail engine emitted invalid ordinal")
            if not re.fullmatch(r"[0-9a-f]{32}", fields[3]):
                raise RuntimeError("native rail engine emitted invalid entropy")
            if not re.fullmatch(r"[0-9a-f]{40}", fields[4]):
                raise RuntimeError("native rail engine emitted invalid address")
            matches.append(
                {
                    "ordinal": int(fields[2]),
                    "entropy": fields[3],
                    "address": "0x" + fields[4],
                }
            )
        elif fields[0] == "RESULT":
            if len(fields) != 5 or result_line is not None:
                raise RuntimeError("native rail engine emitted malformed RESULT record")
            result_line = fields
        elif line:
            raise RuntimeError("native rail engine emitted unexpected stdout")
    if result_line is None or result_line[1] not in {"match", "no_match"}:
        raise RuntimeError("native rail engine emitted no valid RESULT")
    status = result_line[1]
    if len(matches) > 1 or (status == "match") != bool(matches):
        raise RuntimeError("native rail status and match records disagree")
    if (completed.returncode == 0) != (status == "match"):
        raise RuntimeError("native rail exit code and status disagree")
    if not all(re.fullmatch(r"(?:0|[1-9][0-9]*)", value) for value in result_line[2:4]):
        raise RuntimeError("native rail engine emitted invalid counters")
    elapsed = float(result_line[4])
    enumerated, checksum_valid = int(result_line[2]), int(result_line[3])
    if not math.isfinite(elapsed) or elapsed < 0 or not 0 <= checksum_valid <= enumerated:
        raise RuntimeError("native rail engine emitted impossible metrics")
    if enumerated > stop - start:
        raise RuntimeError("native rail engine exceeded requested interval")
    if status == "no_match" and enumerated != stop - start:
        raise RuntimeError("native rail no-match did not cover its complete interval")
    if matches and not start <= int(matches[0]["ordinal"]) < start + enumerated:
        raise RuntimeError("native rail match falls outside processed coverage")
    return NativeResult(
        status=status,
        enumerated=enumerated,
        checksum_valid=checksum_valid,
        elapsed_seconds=elapsed,
        matches=tuple(matches),
        stdout=completed.stdout,
        stderr=completed.stderr,
    )

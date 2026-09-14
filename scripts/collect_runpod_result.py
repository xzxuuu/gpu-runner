#!/usr/bin/env python3
"""Download, decrypt, and independently audit a completed Runpod result bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tarfile
import urllib.request
from pathlib import Path, PurePosixPath

from puzzlegpu.audit import audit_receipts
from puzzlegpu.cli import load_shards
from puzzlegpu.model import Manifest, load_wordlist

ROOT = Path(__file__).resolve().parents[1]


def download(base_url: str, name: str, destination: Path) -> None:
    url = base_url.rstrip("/") + "/" + name
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = response.read()
    destination.write_bytes(payload)


def safe_extract_receipts(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive_path, "r:") as archive:
        members = archive.getmembers()
        if not members:
            raise ValueError("encrypted result archive contains no receipts")
        for member in members:
            path = PurePosixPath(member.name)
            if member.isdir() and member.name in {".", "./"}:
                continue
            if (
                member.isdir()
                or not member.isfile()
                or path.is_absolute()
                or ".." in path.parts
                or path.suffix != ".json"
                or len(path.parts) != 1
            ):
                raise ValueError(f"unsafe receipt archive member: {member.name!r}")
            source = archive.extractfile(member)
            if source is None:
                raise ValueError(f"could not read receipt archive member: {member.name!r}")
            target = destination / path.name
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with source, os.fdopen(descriptor, "wb") as output:
                output.write(source.read())


def collect(base_url: str, key: Path, job: Path, output: Path) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    output.mkdir(parents=True, mode=0o700)
    status_path, summary_path = output / "status.json", output / "summary.json"
    encrypted, checksum_path = output / "receipts.cms", output / "receipts.cms.sha256"
    for name, destination in (
        ("status.json", status_path),
        ("summary.json", summary_path),
        ("receipts.cms", encrypted),
        ("receipts.cms.sha256", checksum_path),
    ):
        download(base_url, name, destination)
    status = json.loads(status_path.read_text())
    summary = json.loads(summary_path.read_text())
    if status.get("status") != "complete" or status.get("outcome") != summary.get("status"):
        raise ValueError("Runpod status is incomplete or disagrees with its summary")
    expected_ciphertext = checksum_path.read_text().strip()
    actual_ciphertext = hashlib.sha256(encrypted.read_bytes()).hexdigest()
    if actual_ciphertext != expected_ciphertext:
        raise ValueError("encrypted receipt checksum mismatch")
    archive_path = output / "receipts.tar"
    subprocess.run(
        [
            "openssl", "cms", "-decrypt", "-binary", "-inform", "DER",
            "-in", str(encrypted), "-inkey", str(key), "-out", str(archive_path),
        ],
        check=True,
    )
    receipts = output / "receipts"
    safe_extract_receipts(archive_path, receipts)
    archive_path.unlink()
    wordlist_path = ROOT / "assets/bip39-english.txt"
    manifest = Manifest.load(job / "manifest.json", wordlist_path)
    shards = load_shards(job / "plan", manifest)
    audit = audit_receipts(
        manifest, shards, receipts, wordlist=load_wordlist(wordlist_path)
    )
    if audit.pending_shards:
        raise ValueError(f"independent audit has {audit.pending_shards} pending shards")
    if (
        summary.get("completed_shards") != audit.completed_shards
        or summary.get("enumerated") != audit.enumerated
        or summary.get("checksum_valid") != audit.checksum_valid
        or summary.get("match_count") != audit.matches
    ):
        raise ValueError("sanitized summary disagrees with independently audited receipts")
    report = {
        "status": "verified",
        "outcome": summary["status"],
        "manifest_id": manifest.manifest_id,
        "completed_shards": audit.completed_shards,
        "enumerated": audit.enumerated,
        "checksum_valid": audit.checksum_valid,
        "matches": audit.matches,
        "encrypted_sha256": actual_ciphertext,
    }
    (output / "verification.json").write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(collect(args.base_url, args.key, args.job, args.output), indent=2))


if __name__ == "__main__":
    main()

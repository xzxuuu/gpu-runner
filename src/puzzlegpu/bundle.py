from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from .canonical import canonical_json_bytes, content_id, sha256_hex, without_keys
from .cli import load_shards
from .model import Manifest
from .native_format import validate_cuda_manifest

BUNDLE_SCHEMA = "puzzlegpu.bundle/v1"
MAX_BUNDLE_UNCOMPRESSED = 2 * 1024 * 1024 * 1024
MAX_DESCRIPTOR_SIZE = 16 * 1024 * 1024


def _zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100600 << 16
    return info


def _validate_descriptor(descriptor: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(descriptor, dict):
        raise ValueError("bundle descriptor must be an object")
    if set(descriptor) != {"bundle_id", "schema", "manifest_id", "files"}:
        raise ValueError("bundle descriptor must contain exactly the v1 fields")
    if descriptor.get("schema") != BUNDLE_SCHEMA:
        raise ValueError("unsupported bundle schema")
    if not isinstance(descriptor.get("manifest_id"), str) or not re.fullmatch(
        r"manifest_[0-9a-f]{24}", descriptor["manifest_id"]
    ):
        raise ValueError("bundle descriptor has an invalid manifest ID")
    expected_id = content_id("bundle", without_keys(descriptor, "bundle_id"))
    if descriptor.get("bundle_id") != expected_id:
        raise ValueError("bundle descriptor content ID mismatch")
    files = descriptor.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("bundle descriptor has no files")
    if "manifest.json" not in files or "plan/index.json" not in files:
        raise ValueError("bundle descriptor lacks its manifest or plan index")
    for name, metadata in files.items():
        if not isinstance(name, str) or name == "bundle.json":
            raise ValueError("bundle descriptor contains an invalid member name")
        if not isinstance(metadata, dict) or set(metadata) != {"sha256", "size"}:
            raise ValueError(f"bundle member metadata is invalid: {name!r}")
        size = metadata.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError(f"bundle member size is invalid: {name!r}")
        digest = metadata.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"bundle member hash is invalid: {name!r}")
    return files


def create_bundle(
    manifest_path: Path,
    plan_directory: Path,
    wordlist_path: Path,
    output: Path,
) -> dict[str, Any]:
    manifest = Manifest.load(manifest_path, wordlist_path)
    validate_cuda_manifest(manifest)
    load_shards(plan_directory, manifest)
    index = json.loads((plan_directory / "index.json").read_text(encoding="utf-8"))
    sources = [("manifest.json", manifest_path), ("plan/index.json", plan_directory / "index.json")]
    sources.extend((f"plan/{name}", plan_directory / name) for name in index["shards"])
    files = {
        name: {"sha256": sha256_hex(path.read_bytes()), "size": path.stat().st_size}
        for name, path in sources
    }
    body = {
        "schema": BUNDLE_SCHEMA,
        "manifest_id": manifest.manifest_id,
        "files": files,
    }
    descriptor = {"bundle_id": content_id("bundle", body), **body}
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.tmp")
    temporary.unlink(missing_ok=True)
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            archive.writestr(_zip_info("bundle.json"), canonical_json_bytes(descriptor) + b"\n")
            for name, path in sources:
                archive.writestr(_zip_info(name), path.read_bytes())
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        **descriptor,
        "archive_sha256": sha256_hex(output.read_bytes()),
        "archive_size": output.stat().st_size,
    }


def extract_bundle(
    archive_path: Path,
    destination: Path,
    *,
    expected_sha256: str,
) -> tuple[Path, Path]:
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("expected bundle SHA-256 must be 64 hexadecimal digits")
    actual_archive_hash = sha256_hex(archive_path.read_bytes())
    if actual_archive_hash != expected_sha256.lower():
        raise ValueError(
            f"bundle archive hash mismatch: {actual_archive_hash} != {expected_sha256.lower()}"
        )
    with zipfile.ZipFile(archive_path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or "bundle.json" not in names:
            raise ValueError("bundle contains duplicate names or lacks bundle.json")
        if any(info.is_dir() or info.flag_bits & 1 for info in infos):
            raise ValueError("bundle must contain only unencrypted regular members")
        if sum(info.file_size for info in infos) > MAX_BUNDLE_UNCOMPRESSED:
            raise ValueError("bundle exceeds the uncompressed size limit")
        if archive.getinfo("bundle.json").file_size > MAX_DESCRIPTOR_SIZE:
            raise ValueError("bundle descriptor exceeds its size limit")
        descriptor = json.loads(archive.read("bundle.json"))
        files = _validate_descriptor(descriptor)
        if set(names) != {"bundle.json", *files}:
            raise ValueError("bundle members do not match its descriptor")
        if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
            raise ValueError("bundle destination must be a real directory")
        if destination.exists() and any(destination.iterdir()):
            raise ValueError("bundle destination must be empty")
        destination.mkdir(parents=True, exist_ok=True)
        for name, metadata in files.items():
            path = PurePosixPath(name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "." in path.parts
                or "\\" in name
                or str(path) != name
            ):
                raise ValueError(f"unsafe bundle member {name!r}")
            info = archive.getinfo(name)
            if info.file_size != metadata["size"]:
                raise ValueError(f"bundle member size mismatch: {name}")
            target = destination.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            descriptor_fd, temporary_name = tempfile.mkstemp(
                prefix=".bundle-member-", dir=target.parent
            )
            temporary = Path(temporary_name)
            digest = hashlib.sha256()
            written = 0
            try:
                with archive.open(info) as source, os.fdopen(descriptor_fd, "wb") as output:
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        written += len(block)
                        if written > metadata["size"]:
                            raise ValueError(f"bundle member expanded beyond size: {name}")
                        digest.update(block)
                        output.write(block)
                    output.flush()
                    os.fsync(output.fileno())
                if written != metadata["size"]:
                    raise ValueError(f"bundle member size mismatch: {name}")
                if digest.hexdigest() != metadata["sha256"]:
                    raise ValueError(f"bundle member hash mismatch: {name}")
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
    return destination / "manifest.json", destination / "plan"

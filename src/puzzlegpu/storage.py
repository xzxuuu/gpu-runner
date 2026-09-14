from __future__ import annotations

import base64
import hashlib
import os
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ObjectLocation:
    scheme: str
    bucket: str
    key: str


def parse_location(uri: str) -> ObjectLocation:
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme in {"s3", "gs"}:
        if not parsed.netloc or not parsed.path.lstrip("/"):
            raise ValueError(f"{parsed.scheme} URI must include bucket and object key")
        if parsed.query or parsed.fragment:
            raise ValueError(f"{parsed.scheme} URI must not contain query or fragment")
        return ObjectLocation(parsed.scheme, parsed.netloc, parsed.path.lstrip("/"))
    if parsed.scheme == "file":
        if parsed.netloc not in {"", "localhost"}:
            raise ValueError("file URI host must be empty or localhost")
        return ObjectLocation("file", "", urllib.parse.unquote(parsed.path))
    if parsed.scheme in {"https", "http"}:
        return ObjectLocation(parsed.scheme, parsed.netloc, uri)
    if not parsed.scheme:
        return ObjectLocation("file", "", str(Path(uri).resolve()))
    raise ValueError(f"unsupported object URI scheme {parsed.scheme!r}")


def join_location(prefix: str, filename: str) -> str:
    if Path(filename).name != filename or filename in {"", ".", ".."}:
        raise ValueError("object filename must be a safe basename")
    location = parse_location(prefix)
    if location.scheme in {"http", "https"}:
        raise ValueError("HTTP(S) output requires an exact signed URL, not a prefix")
    if location.scheme == "file":
        return str(Path(location.key) / filename)
    key = location.key.rstrip("/") + "/" + filename
    return f"{location.scheme}://{location.bucket}/{key}"


def _copy_atomic(source: Path, destination: Path, *, exclusive: bool) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".upload-", dir=destination.parent)
    temporary = Path(temporary_name)
    try:
        with source.open("rb") as input_file, os.fdopen(descriptor, "wb") as output_file:
            shutil.copyfileobj(input_file, output_file, 1024 * 1024)
            output_file.flush()
            os.fsync(output_file.fileno())
        if exclusive:
            try:
                os.link(temporary, destination)
            except FileExistsError:
                return False
        else:
            os.replace(temporary, destination)
        return True
    finally:
        temporary.unlink(missing_ok=True)


def download(uri: str, destination: Path) -> None:
    location = parse_location(uri)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if location.scheme == "file":
        source = Path(location.key)
        if not source.is_file():
            raise FileNotFoundError(source)
        if source.resolve() == destination.resolve():
            return
        _copy_atomic(source, destination, exclusive=False)
        return
    if location.scheme == "s3":
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("install puzzlegpu[aws] to use s3:// URIs") from exc
        boto3.client("s3").download_file(location.bucket, location.key, str(destination))
        return
    if location.scheme == "gs":
        try:
            from google.cloud import storage
        except ImportError as exc:
            raise RuntimeError("install puzzlegpu[gcp] to use gs:// URIs") from exc
        storage.Client().bucket(location.bucket).blob(location.key).download_to_filename(
            str(destination), checksum="auto"
        )
        return
    request = urllib.request.Request(location.key, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=".download-", dir=destination.parent
            )
            temporary = Path(temporary_name)
            try:
                with os.fdopen(descriptor, "wb") as output:
                    shutil.copyfileobj(response, output, 1024 * 1024)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"download failed with HTTP {exc.code}: {uri}") from exc


def download_if_exists(uri: str, destination: Path) -> bool:
    location = parse_location(uri)
    if location.scheme == "file":
        if not Path(location.key).is_file():
            return False
        download(uri, destination)
        return True
    if location.scheme == "s3":
        try:
            import boto3
            from botocore.exceptions import ClientError
        except ImportError as exc:
            raise RuntimeError("install puzzlegpu[aws] to use s3:// URIs") from exc
        client = boto3.client("s3")
        try:
            client.download_file(location.bucket, location.key, str(destination))
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
    if location.scheme == "gs":
        try:
            from google.api_core.exceptions import NotFound
            from google.cloud import storage
        except ImportError as exc:
            raise RuntimeError("install puzzlegpu[gcp] to use gs:// URIs") from exc
        try:
            storage.Client().bucket(location.bucket).blob(location.key).download_to_filename(
                str(destination), checksum="auto"
            )
            return True
        except NotFound:
            return False
    try:
        download(uri, destination)
        return True
    except RuntimeError as exc:
        if "HTTP 404" in str(exc):
            return False
        raise


def put_if_absent(source: Path, uri: str) -> bool:
    location = parse_location(uri)
    if location.scheme == "file":
        return _copy_atomic(source, Path(location.key), exclusive=True)
    digest = hashlib.sha256(source.read_bytes()).digest()
    if location.scheme == "s3":
        try:
            import boto3
            from botocore.exceptions import ClientError
        except ImportError as exc:
            raise RuntimeError("install puzzlegpu[aws] to use s3:// URIs") from exc
        try:
            with source.open("rb") as payload:
                boto3.client("s3").put_object(
                    Bucket=location.bucket,
                    Key=location.key,
                    Body=payload,
                    ContentType="application/json",
                    ChecksumSHA256=base64.b64encode(digest).decode("ascii"),
                    IfNoneMatch="*",
                )
            return True
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"PreconditionFailed", "ConditionalRequestConflict"} or status in {409, 412}:
                return False
            raise
    if location.scheme == "gs":
        try:
            from google.api_core.exceptions import Conflict, PreconditionFailed
            from google.cloud import storage
        except ImportError as exc:
            raise RuntimeError("install puzzlegpu[gcp] to use gs:// URIs") from exc
        try:
            storage.Client().bucket(location.bucket).blob(location.key).upload_from_filename(
                str(source),
                content_type="application/json",
                if_generation_match=0,
                checksum="auto",
            )
            return True
        except (Conflict, PreconditionFailed):
            return False
    raise ValueError("HTTP(S) receipt upload needs provider-specific signed URLs")

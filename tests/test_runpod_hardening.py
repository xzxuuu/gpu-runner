from __future__ import annotations

import hashlib
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from common import WORDLIST_PATH, fixture_task

from puzzlegpu.model import Manifest, build_manifest, write_json
from puzzlegpu.planner import plan_shards
from puzzlegpu.receipts import atomic_write_receipt, build_receipt


class RunpodHardeningTests(unittest.TestCase):
    def test_encrypted_result_round_trip_and_independent_audit(self) -> None:
        from scripts.collect_runpod_result import collect
        from scripts.summarize_receipts import summarize

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            job = root / "job"
            manifest_path = job / "manifest.json"
            raw = build_manifest(
                target_address="0x" + "00" * 20,
                tasks=[fixture_task()],
                wordlist_path=WORDLIST_PATH,
            )
            write_json(manifest_path, raw)
            manifest = Manifest.load(manifest_path, WORDLIST_PATH)
            shard = plan_shards(manifest, manifest.expected_orders)[0]
            plan = job / "plan"
            plan.mkdir()
            filename = f"000000-{shard.shard_id}.json"
            write_json(plan / filename, shard.to_dict())
            write_json(
                plan / "index.json",
                {
                    "schema": "puzzlegpu.plan/v1",
                    "manifest_id": manifest.manifest_id,
                    "target_orders": manifest.expected_orders,
                    "shards": [filename],
                    "expected_orders": manifest.expected_orders,
                },
            )
            receipts = root / "source-receipts"
            atomic_write_receipt(
                receipts,
                build_receipt(
                    manifest_id=manifest.manifest_id,
                    shard_id=shard.shard_id,
                    backend="cuda",
                    status="no_match",
                    enumerated=shard.expected_orders,
                    checksum_valid=1,
                    matches=[],
                    elapsed_seconds=1,
                    engine={},
                ),
            )
            public = root / "public"
            public.mkdir()
            summary = summarize(receipts, "synthetic-canary")
            write_json(public / "summary.json", summary)
            write_json(
                public / "status.json",
                {
                    "schema": "puzzlegpu.runpod-status/v1",
                    "status": "complete",
                    "outcome": "no_match",
                },
            )
            key, cert = root / "key.pem", root / "cert.pem"
            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-days", "1", "-subj", "/CN=test/", "-keyout", str(key),
                    "-out", str(cert),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            archive = root / "receipts.tar"
            with tarfile.open(archive, "w") as tar:
                for path in receipts.glob("*.json"):
                    tar.add(path, arcname=path.name)
            encrypted = public / "receipts.cms"
            subprocess.run(
                [
                    "openssl", "cms", "-encrypt", "-binary", "-aes-256-cbc",
                    "-outform", "DER", "-in", str(archive), "-out", str(encrypted),
                    str(cert),
                ],
                check=True,
            )
            (public / "receipts.cms.sha256").write_text(
                hashlib.sha256(encrypted.read_bytes()).hexdigest() + "\n"
            )
            report = collect(public.as_uri(), key, job, root / "collected")
            self.assertEqual(report["status"], "verified")
            self.assertEqual(report["enumerated"], shard.expected_orders)
            self.assertEqual(report["matches"], 0)
            self.assertNotIn("mnemonic", (public / "summary.json").read_text())


if __name__ == "__main__":
    unittest.main()

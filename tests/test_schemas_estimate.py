from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from common import WORDLIST_PATH, write_fixture

from puzzlegpu.bundle import create_bundle
from puzzlegpu.cli import load_shards
from puzzlegpu.estimate import estimate_run
from puzzlegpu.receipts import build_receipt

ROOT = Path(__file__).resolve().parents[1]


class EstimateTests(unittest.TestCase):
    def test_estimate_scales_linearly_and_prices_gpu_hours(self) -> None:
        result = estimate_run(
            expected_orders=3_600_000,
            orders_per_second_per_gpu=1_000,
            gpu_count=2,
            utilization=1.0,
            hourly_price_per_gpu=0.5,
        )
        self.assertEqual(result.elapsed_seconds, 1800)
        self.assertEqual(result.gpu_hours, 1)
        self.assertEqual(result.estimated_cost_usd, 0.5)


class JsonSchemaTests(unittest.TestCase):
    def test_generated_artifacts_validate(self) -> None:
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema is an optional development dependency")
        schema_names = ("manifest-v1", "plan-v1", "shard-v1", "receipt-v1", "bundle-v1")
        schemas = {
            name: json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text())
            for name in schema_names
        }
        for schema in schemas.values():
            Draft202012Validator.check_schema(schema)

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest_path, plan_directory, manifest = write_fixture(directory)
            index = json.loads((plan_directory / "index.json").read_text())
            shard_raw = json.loads((plan_directory / index["shards"][0]).read_text())
            shard = load_shards(plan_directory, manifest)[0]
            receipt = build_receipt(
                manifest_id=manifest.manifest_id,
                shard_id=shard.shard_id,
                backend="cpu-reference",
                status="no_match",
                enumerated=shard.expected_orders,
                checksum_valid=1,
                matches=[],
                elapsed_seconds=1.0,
                engine={"test": True},
            )
            archive = directory / "bundle.zip"
            create_bundle(manifest_path, plan_directory, WORDLIST_PATH, archive)
            with zipfile.ZipFile(archive) as bundle:
                bundle_raw = json.loads(bundle.read("bundle.json"))

            artifacts = {
                "manifest-v1": json.loads(manifest_path.read_text()),
                "plan-v1": index,
                "shard-v1": shard_raw,
                "receipt-v1": receipt,
                "bundle-v1": bundle_raw,
            }
            for name, artifact in artifacts.items():
                errors = list(Draft202012Validator(schemas[name]).iter_errors(artifact))
                self.assertEqual(errors, [], msg=f"{name}: {errors}")


if __name__ == "__main__":
    unittest.main()

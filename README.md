# PuzzleGPU Runner

PuzzleGPU turns constrained 12-word BIP39 permutation searches into deterministic,
checkpointed jobs that can run on one NVIDIA GPU, every GPU in a workstation, an
AWS Batch array, a Google Batch task group, Kubernetes, or Slurm without changing
the search definition.

The important property is not merely speed. A complete negative result is accepted
only when the GPU's independently counted admissible orders equal the count bound
into the manifest and shard. A GPU hit is reconstructed from its permutation rank
and re-derived with the Python CPU implementation before it is written to a receipt.

## Readiness

The 2026-09-10 repair fixes the planted-witness acceptance gate and removes repeated
full-manifest loading from cloud shards. The complete host test suite passes. The exact literal
model exporter is available as `scripts/export_literal_manifest.py`; see
[Literal datasets](docs/LITERAL_DATASETS.md). The optimized `sm_89` image has passed
physical CUDA acceptance on a Secure NVIDIA L40S. Launch-parameter tuning raised the
representative median to 15,879,754 orders/second, and the encrypted production
canary completed 100,154,880 orders in seven worker seconds. The repeated-word
acceptance suite and both committed literal-repeat searches also passed on the L40S;
their 2,060,795,520 unique anchored orders produced no match. See
[Runpod GPU benchmarks](runpod/BENCHMARKS.md)
for immutable image digests, measurements, pricing, and teardown evidence.

The repaired G3 connector frontier subsequently closed 87,780 novel multisets
(31,853,606,400 anchored orders) with 1,990,871,678 checksum-valid candidates
and no match. Its content-addressed result is retained in the completed-run ledger.

The corrected G5 prose frontier closed a further 351,180 novel multisets
(127,436,198,400 anchored orders) with 7,964,773,362 checksum-valid candidates
and no match. All 1,278 encrypted shard receipts independently audited against
`manifest_afcf8a89f985f58151ec4be0`; the content-addressed result is retained in
the completed-run ledger.

The separated cross-source repeated-`there` G5 cell closed all 7,920 novel
multisets (1,437,004,800 unique anchored orders) with 89,807,250 checksum-valid
candidates and no match. All 15 encrypted shard receipts independently audited
against `manifest_ef82a0b8d4bec1b958c7d146`; the content-addressed result is in
the same duplicate-prevention ledger.

The orchestration, schemas, source-integrity checks, CPU crypto reference, artifact
bundling, cloud-storage adapters, retry semantics, and host side of the vendored
native crypto have been tested locally. CUDA compilation and execution are verified
remotely on the exact digest selected for production; the local Apple Silicon host
still has no NVIDIA driver, `nvcc`, or Docker.

Do not start a large paid run until all three NVIDIA acceptance gates pass:

1. The image builds and its compile-time CTest suite passes.
2. `scripts/acceptance.sh` gives `ACCEPTANCE OK` on the intended GPU image.
3. A representative shard is benchmarked and its negative receipt agrees with the
   CPU reference on `enumerated`, `checksum_valid`, and `status`.

See [Validation](docs/VALIDATION.md) for the exact gate and current evidence.

## Supported search contract

Version 1 deliberately has a narrow, auditable contract:

- English BIP39, exactly 12 words / 128-bit entropy.
- Empty BIP39 passphrase.
- Ethereum address at `m/44'/60'/0'/0/0`.
- Each task supplies exactly 12 BIP39 word occurrences.
- Constraints are fixed word positions and per-word forbidden positions.
- CPU and CUDA support repeated moving words. Equal occurrences are canonically
  ordered so raw factoradic ranks enumerate each unique word permutation once.
- The target is a lowercase Ethereum address.

It does not automatically accelerate arbitrary Python control flow. A future search
must first be expressed as manifest tasks. The NSL exporter is an example adapter.

## Repository map

| Path | Purpose |
|---|---|
| `src/puzzlegpu/` | Manifest validation, exact enumeration, CPU reference, receipts, bundles, cloud object storage, and CLI |
| `native/` | CUDA engine and host/device crypto self-tests |
| `native/vendor/sally/` | Hash-locked MIT-licensed upstream crypto subset |
| `schemas/` | JSON Schema 2020-12 definitions for portable artifacts |
| `requirements/` | Frozen transitive Python graph used by the production image |
| `scripts/` | Build, test, acceptance, multi-GPU, and NSL export tools |
| `cloud/` | AWS Batch, Google Batch, Kubernetes, and Slurm launch material |
| `docs/` | Architecture, validation, operations, performance, cloud, and development guides |

## Fast start

### 1. Run all host-side tests

Python 3.11–3.13 and a C++17 compiler are required. Python 3.14 is not currently
supported because the pinned `coincurve` runtime dependency does not build there.

```bash
cd gpu-runner
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
scripts/test.sh
```

### 2. Build the portable OCI image

Run this on any Docker build host; a GPU is not needed just to compile the image.

```bash
scripts/build_image.sh puzzlegpu:portable portable
```

The default profile uses CUDA 12.9.1 and builds a fat binary for Turing, Ampere,
Ada, Hopper, and current Blackwell compute capabilities. On an R580-or-newer host,
the `latest` profile builds under CUDA 13.3.1:

```bash
scripts/build_image.sh puzzlegpu:cuda13 latest
```

The convenience profile resolves mutable CUDA base-image tags. For a reproducible
release build, provide digest-pinned build and runtime images explicitly:

```bash
PUZZLEGPU_BUILD_IMAGE='nvidia/cuda:12.9.1-devel-ubuntu24.04@sha256:BUILD_DIGEST' \
PUZZLEGPU_RUNTIME_IMAGE='nvidia/cuda:12.9.1-runtime-ubuntu24.04@sha256:RUNTIME_DIGEST' \
scripts/build_image.sh puzzlegpu:portable portable
```

The script rejects a partially specified or non-digest-pinned pair.

For production, pin the base images and the published PuzzleGPU image by digest,
not by mutable tag. Narrow `PUZZLEGPU_CUDA_ARCHITECTURES` to the selected GPU after
the broad image has passed acceptance.

### 3. Run the paid-GPU acceptance gate

```bash
docker run --rm --gpus all \
  --entrypoint /opt/puzzlegpu/scripts/acceptance.sh \
  puzzlegpu:portable
```

The gate runs four independent host crypto vectors, ordinary and boundary-crossing
planted GPU matches, a complete GPU negative, a complete CPU negative, exact coverage
auditing, and CPU/GPU checksum count comparison. It does not expose planted mnemonics
in normal runner logs.

## Run a search

### Export the current NSL branch

From this puzzle repository, the adapter snapshots only source task IDs not already
present in `new/analysis/numeric-selector-search.jsonl`. The example branch is now
complete, so it will intentionally report that no pending tasks remain; select a new
branch or add `--include-completed` only for a deliberate replay:

```bash
gpu-runner/scripts/export_nsl_manifest.py \
  --family nsl4 \
  --selector round-no-winter \
  --output gpu-runner/work/manifest.json
```

Use `--include-completed` only when deliberately replaying prior local coverage.

### Validate and plan deterministic checkpoints

```bash
puzzlegpu validate work/manifest.json
puzzlegpu plan work/manifest.json \
  --target-orders 100000000 \
  --output work/plan
```

The plan covers every manifest task exactly once. Shard IDs derive from manifest ID,
index, and ordered task IDs. Tampering, omission, duplication, unsafe filenames, or
incorrect coverage counts aborts before execution.

### Estimate duration and cost

Use measured end-to-end admissible-order throughput from a representative GPU shard,
not a vendor's theoretical CUDA figure:

```bash
puzzlegpu estimate work/manifest.json \
  --orders-per-second 10000000 \
  --gpus 4 \
  --utilization 0.90 \
  --hourly-price 0.70
```

### Run one GPU

```bash
puzzlegpu run-cuda work/manifest.json \
  --plan work/plan \
  --receipts work/receipts \
  --success-on-no-match
```

Without `--success-on-no-match`, exit code `1` means complete negative coverage.
Schedulers should use the flag so a valid negative is a successful job. Errors use
exit code `2`.

### Run every local GPU

```bash
scripts/run_all_gpus.sh \
  work/manifest.json \
  work/plan \
  work/receipts
```

Workers receive shard indexes modulo worker count, so they never intentionally race.
Receipts are also create-only and reject conflicting overlapping retries.

### Audit the result

```bash
puzzlegpu audit work/manifest.json \
  --plan work/plan \
  --receipts work/receipts
```

A result is globally complete only when `pending_shards` is zero. A `match` receipt
contains the mnemonic and must be treated as a private key; command output only says
where the verified receipt was stored.

## Cloud in four commands

Create one deterministic bundle and record the printed SHA-256:

```bash
puzzlegpu bundle work/manifest.json \
  --plan work/plan \
  --output work/job.puzzlegpu.zip
```

Upload the bundle to S3 or GCS, submit one task per desired GPU using the files under
`cloud/aws` or `cloud/gcp`, then synchronize immutable receipts:

```bash
puzzlegpu sync-receipts work/manifest.json \
  --plan work/plan \
  --receipts-uri s3://PRIVATE_BUCKET/job/receipts/ \
  --output work/cloud-receipts

puzzlegpu audit work/manifest.json \
  --plan work/plan \
  --receipts work/cloud-receipts
```

The same container command supports `s3://`, `gs://`, local paths, and an HTTP(S)
URL for read-only bundle download. AWS uses `AWS_BATCH_JOB_ARRAY_INDEX` and
`AWS_BATCH_JOB_ARRAY_SIZE`; Google uses `BATCH_TASK_INDEX` and `BATCH_TASK_COUNT`;
local, Kubernetes, and Slurm workers use the neutral `PUZZLEGPU_WORKER_INDEX` and
`PUZZLEGPU_WORKER_COUNT` variables. The AWS template still passes an explicit count
so its one-worker and array forms use exactly the same command.

The Google renderer accepts only the physically scoped one-L4 `g2-standard-4` shape,
forces one task per VM, and can bind the paid worker count to `plan/index.json`. Extend
that acceptance matrix deliberately rather than substituting an arbitrary machine type.

See [Cloud portability](docs/CLOUD_PORTABILITY.md) before provisioning anything.

## Safety properties worth preserving

- Manifests, tasks, shards, bundles, and receipts have canonical content-derived IDs.
- The official wordlist and vendored native sources are SHA-256 locked.
- Native batch files are generated only after manifest and full-plan validation.
- CUDA compaction is processed in bounded chunks; buffer overflow cannot silently
  discard checksum-valid candidates.
- A negative receipt is impossible unless the GPU's admissible-order count exactly
  equals the shard's independently computed count.
- A GPU hit must agree on task ID, permutation rank, entropy, mnemonic, derivation,
  and target address under the CPU implementation.
- Existing local or cloud receipts are fully revalidated before they can suppress a
  resumed shard; a forged `match` cannot short-circuit work on its content ID alone.
- Checksum-only diagnostics never write authoritative receipts.
- Atomic/create-only receipt writes prevent a retry from overwriting a different
  outcome.

## Limitations

- No CUDA runtime evidence exists yet from this local Mac; that is the next required
  step, not a hidden assumption.
- CUDA v1 supports distinct moving words only.
- Cloud bundle creation enforces that restriction locally, before an unsupported
  repeated-word family can consume a paid GPU allocation.
- Tasks are the smallest sharding unit. A single enormous task is not split across
  shards, although its CUDA enumeration is internally chunked for memory safety.
- BIP32's astronomically rare invalid-child retry condition is not implemented in
  the vendored GPU primitive. The operational consequence is documented in
  [Validation](docs/VALIDATION.md).
- The artifact content hashes detect accidental corruption and inconsistent retries;
  they are not signatures against an attacker who can rewrite the bucket. Use least
  privilege, versioning/Object Lock, and image digests for adversarial integrity.

## Further reading

- [Architecture and invariants](docs/ARCHITECTURE.md)
- [Manifest authoring](docs/MANIFESTS.md)
- [Validation and acceptance](docs/VALIDATION.md)
- [Operations and recovery](docs/OPERATIONS.md)
- [Performance and sizing](docs/PERFORMANCE.md)
- [AWS, Google Cloud, Kubernetes, and Slurm](docs/CLOUD_PORTABILITY.md)
- [Security](SECURITY.md)
- [Development and vendor updates](docs/DEVELOPMENT.md)
- [Research basis and primary sources](docs/RESEARCH-2026-08-27.md)

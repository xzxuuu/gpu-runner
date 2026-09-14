# Validation and acceptance

## What has been verified locally

As of 2026-09-10, the following checks pass on the Apple Silicon development host
using Python 3.11–3.13:

- 34 Python unit/integration tests covering manifests, exact counts, rank mapping,
  planted CPU recovery, receipt conflicts, audit rules, native protocol parsing,
  deterministic bundles, file-backed cloud upload, cloud renderers, and spot-style
  resume;
- Python bytecode compilation for source, tests, and scripts;
- a fresh wheel build/install outside the source tree, `pip check`, console-entrypoint
  `doctor`, and verification that the wordlist plus all five schemas are installed;
- SHA-256 verification of all 11 vendored source/license files at the locked upstream
  commit;
- SHA-256 verification and 2,048-entry uniqueness of the BIP39 English wordlist;
- Clang C++17 compilation of the shared host/device crypto headers;
- four independent entropy-to-`m/44'/60'/0'/0/0` Ethereum address vectors through
  PBKDF2, BIP32, secp256k1, and Keccak;
- real NSL4 export, manifest validation, shard planning, and native batch serialization;
- reproduction of the completed NSL4 `round-no-winter` branch as a 6,141-task,
  1,980,840,960-order content-addressed manifest, plus correct refusal to emit an
  empty pending manifest;
- exact NSL4 `lake != 8` coverage: 362,880 raw ranks and 322,560 admissible orders
  per task.

The local host cannot verify CUDA compilation, GPU memory behavior, or device results.
Those are explicit acceptance gates below.

## Required first-NVIDIA-host gate

Build the image from a clean checkout:

```bash
scripts/build_image.sh puzzlegpu:acceptance portable
```

The build script fixes the output platform to `linux/amd64`, which is required by the
accepted Google G2 and AWS GPU hosts. After publishing and resolving the repository
digest, audit the immutable image and optionally emit an SPDX JSON SBOM:

```bash
scripts/audit_image.sh \
  REGION-docker.pkg.dev/PROJECT/REPOSITORY/puzzlegpu@sha256:DIGEST \
  work/puzzlegpu.spdx.json
```

The audit rejects a root or non-amd64 image, an unexpected entrypoint, missing native
or acceptance executables, and common embedded search bundles, private match files,
keys, environment files, and macOS metadata. It also runs `doctor` without network
access.

The Docker build compiles `puzzlegpu-cuda`, compiles the plain C++ host self-test, and
runs both binaries' host-only vector tests under CTest. A build that omits CTest or
uses a previously built native binary does not satisfy the gate.

Then run:

```bash
docker run --rm --gpus all \
  --entrypoint /opt/puzzlegpu/scripts/acceptance.sh \
  puzzlegpu:acceptance
```

Acceptance succeeds only when:

1. Python CPU crypto passes its canonical vector.
2. Vendored source hashes and wordlist hash match their locks.
3. Native host crypto passes four vectors.
4. A production-shaped 9! rank task with anchors at positions 1, 5, and 12 completes
   on CPU.
5. The same negative completes on CUDA.
6. CPU and CUDA agree on `status`, `enumerated`, and `checksum_valid`.
7. A planted target is found by CUDA; `verify_acceptance.py` explicitly requires
   exactly one match and compares address, mnemonic, entropy and rank with the fixture.
8. Python reconstructs its exact factoradic rank and re-derives its address.
9. All receipts pass the independent auditor.

The host regression suite rejects an always-negative planted result and a changed
fixture rank. The full shell gate has also been exercised against a deliberately
broken checksum-only backend: it must exit nonzero without `ACCEPTANCE OK`.
This is a gate regression, not physical CUDA acceptance.

Save the acceptance output, image digest, driver version, GPU model, and receipts with
the run records.

## Representative differential test

The 362,880-rank fixture exercises the dominant three-anchor/nine-moving-word puzzle
geometry, but it does not cover every family-specific forbidden-position or repeated-
word rule. Before a long run, take one normal shard from the intended manifest and run
it through both backends when the CPU cost is tolerable:

```bash
puzzlegpu run-cpu work/manifest.json \
  --plan work/plan \
  --receipts work/differential-cpu \
  --shard SHARD_ID \
  --success-on-no-match

puzzlegpu run-cuda work/manifest.json \
  --plan work/plan \
  --receipts work/differential-cuda \
  --shard SHARD_ID \
  --success-on-no-match
```

Compare the two receipt fields exactly:

- `enumerated`
- `checksum_valid`
- `status`

Address derivation is the dominant cost, so a checksum-only CPU diagnostic can check
enumeration cheaply:

```bash
puzzlegpu run-cpu work/manifest.json \
  --plan work/plan \
  --receipts work/unused \
  --shard SHARD_ID \
  --checksum-only
```

Checksum-only mode intentionally writes no receipt and cannot prove a wallet negative.

## Negative-result acceptance

A full search is not complete because every process exited. It is complete only when:

```bash
puzzlegpu sync-receipts work/manifest.json \
  --plan work/plan \
  --receipts-uri OBJECT_PREFIX \
  --output work/final-receipts

puzzlegpu audit work/manifest.json \
  --plan work/plan \
  --receipts work/final-receipts
```

returns zero and reports `pending_shards: 0`. The auditor rejects foreign shards,
wrong manifest IDs, partial negative coverage, impossible match coverage, match task
membership errors, violated anchors/forbidden positions, wrong addresses, failed CPU
derivation, and CUDA matches lacking `cpu_verified: true`.

## Fault-injection tests worth running once

On a low-cost test job:

1. terminate a worker halfway through a shard;
2. confirm no receipt exists for that shard;
3. retry and confirm the shard restarts and uploads once;
4. run two workers deliberately on the same shard;
5. confirm equivalent outcomes converge and a changed counter is rejected;
6. corrupt one byte in the bundle and confirm pre-execution hash failure;
7. corrupt one receipt and confirm sync/audit failure;
8. set an incorrect `worker_count` for one child and confirm final audit shows a gap
   rather than declaring success.

## Known cryptographic edge case

The vendored BIP32 primitive ignores the standard invalid-child retry branch when an
HMAC left half is at least the secp256k1 order or the derived scalar is zero. The
probability is on the order of 2^-128 per derivation step; at the intended search
sizes it is vastly below hardware fault rates, but it is still a formal deviation.
The Python verifier raises rather than silently accepting such a case. A future v2
should implement identical retry semantics on CPU and GPU before this engine is used
for search spaces remotely approaching cryptographic scale.

## CUDA code review checklist

- Build with `-lineinfo` and no `--use_fast_math`.
- Run Compute Sanitizer `memcheck` and `racecheck` on the six-order fixture.
- Inspect `nvcc --resource-usage` for register spills after any crypto change.
- Test at least one Turing/Ampere or Ada GPU and one Blackwell GPU when claiming the
  broad fat binary.
- Force PTX JIT on a disposable test to confirm a forward-compatible PTX image exists
  when that is part of the selected CMake architecture configuration.
- Re-run the differential gate after changing CUDA, compiler, architecture list,
  driver family, vendored source, wordlist, or optimization flags.

Suggested sanitizer commands on the built image:

```bash
mkdir -p work/acceptance
docker run --rm --gpus all \
  --user "$(id -u):$(id -g)" \
  -v "$PWD/work/acceptance:/work/acceptance" \
  --entrypoint /opt/puzzlegpu/scripts/acceptance.sh \
  puzzlegpu:acceptance /work/acceptance

docker build --pull --target native-build \
  --tag puzzlegpu:cuda-tools .

docker run --rm --gpus all \
  -v "$PWD/work/acceptance:/work/acceptance:ro" \
  --entrypoint compute-sanitizer \
  puzzlegpu:cuda-tools \
  --tool memcheck /build/native/puzzlegpu-cuda \
  --batch /work/acceptance/acceptance-negative.pgbatch \
  --device 0 --batch-tasks 1 --capacity 1048576

docker run --rm --gpus all \
  -v "$PWD/work/acceptance:/work/acceptance:ro" \
  --entrypoint compute-sanitizer \
  puzzlegpu:cuda-tools \
  --tool racecheck /build/native/puzzlegpu-cuda \
  --batch /work/acceptance/acceptance-negative.pgbatch \
  --device 0 --batch-tasks 1 --capacity 1048576
```

The explicit acceptance directory is preserved and contains the generated native
batch. `native-build` is based on the CUDA development image, which supplies the
sanitizer tooling omitted from the slim runtime stage. The native binary returns `1`
for a complete negative, so sanitizer wrappers must not mistake that result for a
memory error; inspect both sanitizer output and the final `RESULT` record.

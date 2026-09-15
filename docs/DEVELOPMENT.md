# Development and maintenance

## Environment

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
scripts/test.sh
```

`scripts/test.sh` uses `PYTHON_BIN` when set, otherwise the repository `.venv` when
present, and finally `python3`. This makes direct invocations reproducible without
depending on shell activation while retaining an explicit CI override.

The core supports Python 3.11–3.13. Native host tests require a C++17 compiler. CUDA builds
use CMake 3.24+, Ninja, and a compatible CUDA toolkit.

## Test layers

- `unittest`: artifact semantics, exact enumeration, CPU crypto, protocol parsing,
  receipt auditing, cloud file-store emulation, deterministic bundles, and estimator.
- JSON Schema checks: enabled when the dev extra is installed.
- host C++ vectors: compile shared `__host__ __device__` crypto without CUDA.
- CUDA compile CTest: built into the OCI image and CI CUDA job.
- physical GPU acceptance: `scripts/acceptance.sh`.
- representative CPU/GPU differential: required per release/toolchain/GPU profile.

No unit-test mock can replace the physical-GPU acceptance gate.

## Style and compatibility

- Format Python for standard Ruff-compatible style.
- Keep cloud SDK imports lazy so core/local installs do not require them.
- Keep generated artifacts canonical and versioned; never reinterpret v1 fields.
- Keep the native stdout protocol tab-delimited and machine-parseable. Add a protocol
  version before changing field meaning.
- Preserve interactive exit `1` for complete negative and scheduler-success behavior
  through `--success-on-no-match`/`run-cloud`.
- Preserve CPU re-verification for every hit.

## Updating vendored crypto

1. Review the upstream commit and every copied/transitively included file's license.
2. Confirm no GPL or incompatible source entered the selected header closure.
3. Copy only required files and the exact upstream license.
4. Update commit and tree in `native/vendor/sally/UPSTREAM.json`.
5. Recompute every file SHA-256.
6. Run `scripts/verify_vendor.py`.

Intentional local edits to vendored files must retain the original digest in
`files` and be declared in `local_modifications` with the matching upstream
digest, the current digest, and a reason. This keeps the upstream lock honest
while making reviewed patches fail closed if their bytes change.
7. Run host vectors, CUDA compile, Compute Sanitizer, planted/negative acceptance, and
   a representative differential shard.
8. Update `THIRD_PARTY_NOTICES.md` and the changelog.

Do not edit locked vendor files in place. Put PuzzleGPU-specific behavior in project
headers/source or record a clearly reviewed patch series with new hashes and notices.

## Updating CUDA

Before changing the portable default:

- verify official container tag and resolve its multi-arch digest;
- verify driver-family requirements on every intended provider;
- check supported `nvcc --list-gpu-code` architectures;
- rebuild broad and target-specific images;
- run CTest, sanitizer, and physical acceptance;
- benchmark the same shard on the same GPU/driver;
- record compiler, ptxas, register, spill, image, and binary hashes;
- update the dated research document.

CUDA 13.x must not silently replace CUDA 12.9 for hosts below R580.

## Updating Python dependencies

1. Check direct releases against PyPI and upstream changelogs.
2. Update exact direct pins in `pyproject.toml`.
3. Resolve `.[cloud]` in a fresh Python 3.11–3.13 virtual environment.
4. Replace `requirements/runtime.constraints.txt` with that environment's complete
   runtime-only freeze; do not include PuzzleGPU itself or development tools.
5. Install again from scratch under the constraint file and run `pip check`.
6. Build a wheel, inspect its contents, run all host tests, and rebuild the OCI image.
7. Generate an SBOM and vulnerability scan for the resulting image.

The constraints make one reviewed image build repeatable. They are intentionally
version locks rather than cross-platform wheel-hash locks; the immutable published
OCI digest is the production deployment identity.

## Releasing an image

1. Make the worktree clean and tag a version.
2. Run all host tests.
3. Build with base images pinned by digest.
4. Generate an SBOM and vulnerability scan with the organization's standard tool.
5. Publish by immutable digest.
6. Sign/attest the digest where registry policy supports it.
7. Run physical acceptance from the published digest.
8. Store acceptance artifacts and driver/GPU metadata.
9. Only then use the digest in cloud job definitions.

## CI

`.github/workflows/ci.yml` is included so `gpu-runner` can be used as its own repository.
In the parent puzzle repository, nested workflows are not discovered by GitHub; move or
mirror the file to the repository root if CI activation is desired.

The workflow pins action commits, runs the Python/host suite, and compiles CUDA 12.9 for
Ada as a representative architecture. CI has no physical GPU and does not claim runtime
acceptance.

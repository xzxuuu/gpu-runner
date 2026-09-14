# PuzzleGPU engineering handoff

## Current state

The provider-neutral runner is implemented under this folder. The CPU/orchestration
suite, source-integrity checks, four-vector host native crypto test, deterministic
bundle, local object-store emulation, retry path, and real NSL4 export/plan/native-batch
path pass locally.

The local NSL4 `round-no-winter`, `lake != 8`, without-`goat` branch is now complete:
6,141/6,141 tasks, 1,980,840,960 admissible orders, 123,827,803 checksum-valid wallet
derivations, and zero matches. There is no background process from that branch to
preserve.

The development host has no NVIDIA GPU, CUDA compiler, or Docker. CUDA compile and
physical runtime acceptance remain mandatory and are the next work item. This is an
explicit readiness boundary, not a minor documentation TODO.

Google Batch launch material now enforces one task per VM, one accepted L4 machine
shape, a one-worker canary default, plan-bounded worker counts, and scheduler limits.
Use `cloud/gcp/render_acceptance_job.py` to run the exact image digest through the
non-retrying Standard-L4 gate before rendering a Spot search job. CUDA receipts include
allowlisted image and cloud execution provenance.

The research GPU closure proposal also discusses a 13-path multi-index pass. Runner v1
does not implement that contract: manifests and CUDA currently bind only
`m/44'/60'/0'/0/0`. Do not describe an index-0 Google run as multi-index coverage.

## Start here

```bash
python -m pip install -e '.[dev]'
scripts/test.sh
```

Read in this order:

1. `README.md`
2. `docs/ARCHITECTURE.md`
3. `docs/VALIDATION.md`
4. `docs/CLOUD_PORTABILITY.md`
5. `SECURITY.md`

## Next operator actions

1. Build `puzzlegpu:acceptance` on a Docker-capable host.
2. Run the image acceptance script on a low-cost NVIDIA GPU.
3. If it fails to compile, repair CUDA source without weakening counters or CPU hit
   verification; rerun all host tests.
4. Run Compute Sanitizer on the tiny fixture.
5. Choose the next puzzle branch, then export its pending NSL manifest. Use
   `--include-completed` only for an intentional replay or differential test.
6. Plan 5–15 minute shards based on the first representative GPU rate.
7. Run one representative CPU/GPU differential.
8. Choose AWS or Google based on quota, availability, and measured cost/order.
9. Publish/pin the accepted image digest, bundle, and receipts.

## Real NSL integration observations

On 2026-08-27, an NSL4 `round-no-winter` pending snapshot contained 2,349 tasks and
757,693,440 admissible orders after excluding ledger-completed source IDs. It planned
into eight shards at a 100,000,000-order target. The first shard serialized 310 tasks
and 99,993,600 orders; each task had 362,880 raw ranks and exactly 322,560 allowed
orders under `lake != 8`.

That snapshot was historical: the branch later completed with the totals recorded
above. A normal pending export now correctly refuses to create an empty manifest.
An intentional `--include-completed` replay remains useful for GPU differential tests.

## Important invariants

- No negative receipt without exact device/manifest coverage equality.
- No GPU match receipt without independent CPU rank and address verification.
- No checksum-only receipt.
- No overwrite of a different existing receipt.
- No cloud run without an out-of-band bundle SHA-256.
- No paid production run before physical GPU acceptance from the exact image digest.

## Known limitations

- 12-word English BIP39 only.
- Empty passphrase and fixed Ethereum BIP44 path only.
- Distinct moving words required by CUDA v1.
- Bundle creation rejects repeated moving occurrences before cloud upload. Some
  proposed source/rules catalogues can generate repeated identities and require either
  source-family filtering or a future audited repeated-occurrence CUDA protocol.
- Tasks are the smallest durable shard unit.
- BIP32 invalid-child retry edge case remains unimplemented in native code.
- Content IDs are integrity aids, not cryptographic signatures against a writer with
  full bucket access.

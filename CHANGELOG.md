# Changelog

## Unreleased

- Fixed the physical acceptance gate to require exact recovery of its planted wallet;
  an always-negative backend can no longer print `ACCEPTANCE OK`.
- Reused validated state and the native binary digest across cloud shards, removing
  per-shard full-manifest reloads. Added exact unrestricted multiset counting and
  avoided rebuilding full task-ID collections on the negative path.
- Added separate complete-worker timing events and pre-checkpoint shard wall timing,
  preserving the v1 receipt's native elapsed time and checkpoint compatibility.
- Added deterministic literal-model exports: 99,825 base tasks and 45,375 disjoint
  assurance additions, with CUDA validation and optional portable bundles.
- Expanded host regression coverage to 34 tests, including planted rejection,
  multi-shard initialization reuse/resume, and repeated-word count cross-checks.

- Forced Google Batch GPU jobs to one task per VM and restricted CUDA v1 launches to
  the physically scoped single-L4 `g2-standard-4` shape.
- Added a cost-safe one-worker default, Google Batch limit checks, and optional plan
  index binding that rejects workers with no assigned shards.
- Added immutable image, machine, accelerator, and scheduler provenance to CUDA
  receipts without copying secrets from the environment.
- Added a dedicated non-retrying Standard-L4 physical acceptance job renderer.
- Documented conditional GCS prefix binding for bundles and private match receipts.
- Made the native stdout protocol fail closed on unexpected or non-canonical records.
- Disabled Python/native core dumps and expanded CUDA buffer scrubbing on success and
  error paths so mnemonic, seed, and private-key working data is not persisted.
- Fixed production builds to `linux/amd64` and added an immutable-image audit for user,
  architecture, entrypoint, host vectors, embedded secrets, and optional SPDX SBOM.
- Expanded Google, bundle, and native protocol regression coverage to 31 host tests.
- Upgraded physical acceptance from a six-rank toy to the puzzle's dominant three-
  anchor, nine-moving-word, 362,880-rank geometry.
- Made cloud bundle creation fail locally when a puzzle task contains repeated moving
  words outside the CUDA v1 contract.

## 0.1.0 — 2026-08-27

- Added canonical manifest, task, shard, bundle, and receipt formats.
- Added exact CPU multiset/position counting and reference wallet derivation.
- Added CUDA permutation, BIP39 checksum, PBKDF2, BIP32, secp256k1, and Keccak pipeline.
- Added bounded compaction chunks and exact GPU negative-coverage enforcement.
- Added factoradic-rank and independent CPU verification for GPU hits.
- Added deterministic modulo partitioning for local and cloud array workers.
- Added atomic/create-only local, S3, and GCS receipts with conflict detection.
- Added deterministic hash-verified job bundles and safe extraction.
- Added AWS Batch, Google Batch, Kubernetes, Slurm, Compose, and generic Docker launch
  material.
- Added a dated transitive runtime constraint set and exact build-frontend/backend
  pins for repeatable provider images.
- Added NSL1–NSL4 exporter with ledger-completed task exclusion.
- Added 26 host tests (the schema test uses the optional dev extra), four native host
  vectors, container CTest, physical-GPU acceptance workflow, and source hash
  verification.
- Documented the explicit pending CUDA compile/runtime acceptance gate.

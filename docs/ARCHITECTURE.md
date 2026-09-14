# Architecture and correctness invariants

## Design objective

PuzzleGPU separates a puzzle hypothesis from a particular machine. The hypothesis is
captured once in a canonical manifest; execution plans, local processes, rented VMs,
and cloud array jobs are disposable projections of that immutable definition.

```text
source hypothesis / local task generator
                  |
                  v
       content-addressed manifest
                  |
          exact CPU counting
                  |
                  v
       deterministic shard plan
          /        |         \
     CPU ref   local CUDA   cloud CUDA array
          \        |         /
           atomic shard receipts
                  |
        independent final audit
```

## Artifact chain

### Manifest

The manifest binds:

- target address, derivation path, network, and empty passphrase;
- exact SHA-256 of the English BIP39 wordlist;
- every task's 12-word multiset, anchors, and forbidden positions;
- an exact independently calculated candidate count for every task;
- provenance metadata that does not influence task identity.

Task IDs are SHA-256 prefixes over the normalized semantic task. Manifest ID is a
SHA-256 prefix over the complete manifest body. Full 256-bit hashes remain available
for wordlists, bundles, binaries, and vendored sources; short IDs are namespaced and
used for human-operable artifact names, not adversarial signatures.

### Plan and shards

The planner groups whole tasks until a target admissible-order count is reached. It
does not split a task, reorder tasks, or alter constraints. Plan validation proves:

- shard indexes are canonical and consecutive;
- each task occurs exactly once;
- no task is missing or unknown;
- each shard count is the sum of its manifest tasks;
- the plan total equals the manifest total;
- shard file names cannot escape the plan directory;
- each shard ID recomputes from manifest ID, index, and ordered task IDs.

Worker `i` of `n` owns exactly the shards whose `shard.index % n == i`. This is the
same rule on a workstation, AWS Batch, Google Batch, Kubernetes, and Slurm.

### Portable job bundle

The ZIP bundle contains only `manifest.json`, `plan/index.json`, shard JSON files,
and `bundle.json`. ZIP member timestamps and ordering are fixed so identical input
produces identical bytes. The runner requires an out-of-band SHA-256 of the entire
archive, then verifies each member's size and SHA-256 before writing it. Absolute
paths, parent traversal, duplicate members, undeclared files, and oversized expanded
bundles are rejected.

### Receipt

A receipt is one shard's durable checkpoint. It records content IDs, backend, status,
admissible orders, checksum-valid candidates, matches, elapsed time, engine identity,
and host architecture. Receipt ID covers the canonical body.

Receipt creation is atomic and non-overwriting. A second writer may accept an existing
receipt only when the semantic outcome—manifest, shard, status, counters, and matches—
and backend—is identical. Different timing or host metadata is harmless; different
coverage or provenance is a hard conflict.

## Exact candidate enumeration

The CPU counter uses dynamic programming over remaining word multiplicities, open
positions, and forbidden positions. The CPU search uses lexicographic unique
permutations and is the reference for repeated words.

CUDA v1 has a stricter input contract: all moving occurrences must be distinct. It
sorts moving words, maps integer ranks to permutations with factoradic unranking, and
carries each word's allowed-position mask as the pool is permuted. Every admissible
permutation increments a 64-bit device counter before checksum filtering.

For a complete negative, these three quantities must agree:

```text
manifest DP count == shard expected count == CUDA device allowed_count
```

Any disagreement exits as an error and produces no receipt.

## CUDA pipeline

Each group of tasks with the same moving-word factorial is processed in bounded raw
chunks:

1. Factoradic rank generates a complete candidate ordering.
2. Allowed-position masks reject prohibited orderings.
3. The device increments the admissible-order counter.
4. The 132 BIP39 bits are packed and the 4-bit checksum is tested.
5. Checksum-valid 128-bit entropy is compacted into a bounded buffer.
6. PBKDF2-HMAC-SHA512 derives the 64-byte BIP39 seed.
7. BIP32 derives `m/44'/60'/0'/0/0` over secp256k1.
8. Keccak-256 derives the Ethereum address and compares its last 20 bytes.

The raw chunk has at most as many candidates as the output capacity. Therefore even
the pathological case in which every candidate passes checksum cannot overflow the
compaction buffer. Seeds and compacted candidates are scrubbed before device memory
is released.

## Hit verification

The native engine emits only task ID, rank, 128-bit entropy, and address. Python then:

1. verifies task ID belongs to the manifest;
2. converts entropy to the BIP39 mnemonic using the locked wordlist;
3. independently derives the Ethereum address using `hashlib`, `hmac`, Coincurve,
   and PyCryptodome Keccak;
4. reconstructs the factoradic permutation at the reported rank;
5. proves that rank, entropy, word multiset, anchors, and forbidden positions all
   describe the same candidate;
6. writes `cpu_verified: true` into the receipt.

The CLI never prints a discovered mnemonic to ordinary logs.

## Failure and interruption semantics

- Before receipt creation: a retry repeats only the interrupted shard.
- During local receipt creation: temporary data is fsynced and linked atomically.
- During object upload: S3 uses `If-None-Match: *`; GCS uses generation-match zero.
- After receipt creation: any worker may detect and skip that shard.
- Conflicting result: execution stops for investigation; no last-writer-wins policy.
- Complete negative: exit `1` interactively, or `0` with
  `--success-on-no-match`/`run-cloud` so schedulers do not retry valid work.
- Match: the current worker stops after uploading the match receipt. Other independent
  workers may finish their current shard; the operator can cancel them after securely
  retrieving and verifying the match.

## Trust boundaries

The CPU reference and CUDA code share a task/batch format but use different candidate
and address derivation implementations. They do share the vendored native primitive
internally between host self-tests and device code. Four entropy-to-address vectors,
the planted witness, exact negative, and per-run hit verification provide layered
evidence; they are not a formal proof of the cryptographic implementation.

Object-store IAM, cloud control plane, base images, compiler, driver, and physical GPU
remain external trust dependencies. Content hashes prevent accidental mutation and
inconsistent retries, while digest-pinned images and cloud-side object immutability
reduce supply-chain and operator risk.

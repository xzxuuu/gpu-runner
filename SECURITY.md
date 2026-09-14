# Security policy and operational guidance

## Authorized use

Use this runner only for wallet-recovery or public-puzzle searches you are authorized
to perform. The software derives private keys and can expose effective signing material
when it finds a match.

## Sensitive data

The target address, manifest, plan, and negative receipts are normally public or
non-secret puzzle material. A positive receipt is a secret equivalent to a wallet seed.
Treat the entire receipt prefix as sensitive because status can change during a run.

- Use private buckets and least-privilege workload identities.
- Never put cloud access keys, mnemonics, or passphrases in manifests, images, job
  definitions, environment variables, or logs.
- Keep object-store versioning and encryption enabled.
- Consider retention lock/Object Lock for negative-result integrity, but keep positive
  receipt access narrowly controlled.
- Pull and run images by digest.
- Use a dedicated short-lived cloud account/project or role when practical.
- Sweep a found wallet from a trusted machine, not from the rented worker.
- Destroy worker disks and revoke roles after the run.

The CLI suppresses mnemonic output, but receipts contain it. Native stdout is captured
by the wrapper. Avoid running the native binary directly against a real target under a
central logging agent.

## Integrity model

Canonical hashes detect corruption and inconsistent retries. They do not authenticate
an artifact against an attacker who can replace it and recompute hashes. For stronger
integrity:

- keep the manifest, plan, and bundle SHA-256 offline;
- use an immutable image digest and verify its registry signature/attestation;
- enable bucket versioning and, when needed, retention/Object Lock;
- separate submitter, worker, and auditor credentials;
- synchronize and audit on a trusted machine.

## Dependency and source policy

- Direct Python requirements are pinned in `pyproject.toml`; the production image also
  constrains the resolved AWS/GCP transitive graph in
  `requirements/runtime.constraints.txt`.
- Vendored CUDA crypto is pinned by repository commit, tree, and per-file SHA-256 in
  `native/vendor/sally/UPSTREAM.json`.
- `scripts/verify_vendor.py` fails on any vendor or wordlist change.
- Base OCI tags are legible in the Dockerfile but must be resolved and pinned by digest
  in a production build record.
- Cloud SDKs use ambient workload identity; static credentials are not supported by
  runner configuration.

An initially considered CUDA recovery repository was not used because its top-level
license did not cleanly describe all bundled source licenses. The selected Sally subset
is MIT-licensed and its exact upstream license is retained.

## Reporting a vulnerability

This is a local puzzle-engineering project, not a hosted service. Record a suspected
correctness or secret-handling issue privately, stop active paid runs, preserve the
manifest/image/receipt evidence, and repeat the smallest acceptance fixture that
reproduces it. Do not publish a discovered real mnemonic in an issue or chat.

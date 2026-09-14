# Operations and recovery

## Preflight record

Before spending money, record:

- manifest ID and full manifest file SHA-256;
- job bundle SHA-256;
- shard count and total expected orders;
- OCI image repository digest;
- CUDA build profile and compiled architectures;
- GPU model, driver version, cloud region/zone, and pricing model;
- worker count and target orders per shard;
- private receipt destination and retention policy;
- acceptance result from the same image digest.

`puzzlegpu doctor` validates the CPU vector, wordlist, vendor locks when source is
present, and native host vectors:

```bash
puzzlegpu doctor
```

On the GPU host, also record:

```bash
nvidia-smi --query-gpu=name,uuid,driver_version,memory.total \
  --format=csv,noheader
```

## Shard sizing

The target should bound interruption loss, not maximize a benchmark. For spot/preempted
capacity, choose a shard around 5–15 minutes after measuring one representative task.
For stable on-demand capacity, 15–60 minutes reduces artifact overhead while retaining
useful checkpoints.

The planner never splits a task. If one task exceeds the target, that task becomes a
larger shard. Rework the source adapter or add rank-range subsharding in a new schema
version if this produces unacceptable retry loss.

Do not change the plan after workers start. A re-plan changes shard IDs even though the
manifest is the same, and its receipts must live under a separate prefix.

## Local bare process

```bash
puzzlegpu run-cuda manifest.json \
  --plan plan \
  --receipts receipts \
  --device 0 \
  --batch-tasks 64 \
  --capacity 8388608 \
  --success-on-no-match
```

`capacity` controls the maximum compacted checksum-valid candidates and the raw
enumeration chunk. Approximate device buffers are `64 * capacity` bytes for seeds plus
candidate structs and small control buffers. One million is the conservative portable
default. Physical L40S tuning promoted 8,388,608 with 64 batch tasks; retain the
smaller default for an unmeasured GPU until acceptance and a parameter sweep pass.

`batch-tasks` groups tasks with the same factorial size. More tasks amortize launches;
capacity still bounds raw chunks, so increasing it mainly affects descriptor batching
and task locality rather than unsafe compaction growth.

## Local OCI container

```bash
docker run --rm --gpus all \
  --user "$(id -u):$(id -g)" \
  -v "$PWD/work:/work" \
  IMAGE_BY_DIGEST \
  run-cuda /work/manifest.json \
  --plan /work/plan \
  --receipts /work/receipts \
  --success-on-no-match
```

For all visible GPUs, use `scripts/run_all_gpus.sh` inside a source checkout or
`compose.yaml`. Ensure the bind-mounted `work` directory is writable by container UID
10001, or override the user as shown above.

## Pause, terminate, and resume

There is no unsafe in-shard checkpoint. To pause:

1. send SIGTERM once;
2. allow the container runtime to stop the process;
3. retain the receipt directory or object prefix;
4. restart with exactly the same manifest and plan.

A terminated current shard is repeated; every completed receipt is skipped. Never
manufacture a receipt from console counters or a partial run.

For Kubernetes and cloud Batch, configure at least enough termination grace for object
uploads, but assume a hard preemption can occur at any instruction. Correctness depends
only on completed receipts.

## Cloud artifact lifecycle

1. Build and publish an image by digest.
2. Create a bundle and copy its printed archive SHA-256 into the job definition.
3. Upload to a private, versioned S3/GCS object.
4. Give workers read access only to the bundle and get/create access only to their
   receipt prefix.
5. Submit deterministic array workers.
6. Monitor scheduler failures and receipt count, not mnemonic logs.
7. Synchronize receipts locally.
8. Audit against the original manifest and plan.
9. If a match exists, secure it before canceling or cleaning anything.
10. Revoke the worker role and expire temporary cloud resources.

## Match handling

A match receipt contains effective private-key material. Immediately:

- restrict the receipt object and local file permissions;
- independently re-run `puzzlegpu audit` on a trusted offline machine;
- import/sweep using a trusted wallet workflow outside the rented VM;
- do not paste the mnemonic into tickets, chat, CI logs, or provider support;
- cancel remaining workers only after the receipt is durable in two secure places;
- destroy ephemeral disks and remove cloud logs/artifacts that might contain old
  pre-hardening runner output.

Current CLI output does not print the mnemonic, but the receipt necessarily contains
it. Native stdout is captured by the Python wrapper and is not copied to cloud logs.
Both the Python runner and native child disable core dumps before processing candidates.

## Monitoring

Useful signals:

- scheduler child success/failure count;
- number of receipt objects versus planned shards;
- GPU utilization, power, temperature, and ECC/Xid errors;
- receipt `enumerated / elapsed_seconds` for throughput drift;
- receipt `checksum_valid / enumerated`, expected near 1/16 over large unbiased sets;
- spot interruption and retry count;
- object precondition conflicts, which should be rare and semantically identical.

Google Batch receipts include allowlisted execution provenance injected by the rendered
job: the full image digest, machine type, accelerator, and task index/count. Treat a
missing or unexpected provenance field as a canary failure before scaling the job.

A checksum ratio near but not exactly 1/16 is normal. A dramatic shift, a coverage
count mismatch, or a throughput collapse after a driver/image change warrants stopping
the run and repeating acceptance.

## Exit codes

| Command/result | Exit |
|---|---:|
| Match | 0 |
| Complete negative, interactive `run-cpu`/`run-cuda` | 1 |
| Complete negative with `--success-on-no-match` | 0 |
| Partial CPU diagnostic due to `--max-orders` | 3 |
| Validation, native, I/O, or protocol error | 2 |
| `run-cloud` completed assigned work, match or negative | 0 |
| `sync-receipts` has missing objects | 1 |
| `audit` has pending shards | 1 |

## Disaster recovery

Keep these small artifacts outside the compute account:

- manifest;
- plan directory;
- exact job bundle and its SHA-256;
- image digest and build log;
- receipts synchronized so far;
- acceptance evidence;
- cloud job IDs and worker count.

With them, another provider can resume by uploading the same bundle and pointing its
workers at either the same receipt bucket (cross-cloud credentials permitting) or a
copied receipt prefix. Final audit is provider-independent.

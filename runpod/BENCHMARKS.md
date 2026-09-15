# Runpod GPU benchmark — 2026-09-14

## Method

The benchmark contains no real puzzle inputs. It uses 276 deterministic synthetic
tasks with the production nine-moving-word geometry, an all-zero negative target,
and one 100,154,880-order shard. Each architecture-specific image runs the native
batch three times and publishes only GPU metadata, counters, and timings.

Build: <https://github.com/xzxuuu/gpu-runner/actions/runs/34865370294>

| Architecture | Benchmark image digest |
| --- | --- |
| `sm_86` | `ghcr.io/xzxuuu/puzzlegpu@sha256:f805b4546e5a464982874c24a4353f16772cb4972de4f9acc97edc202b82884b` |
| `sm_89` | `ghcr.io/xzxuuu/puzzlegpu@sha256:c4c941b02970e77b223e54126f91f480b903ab327c5f8a54c39311bfa642d77d` |
| `sm_120` | `ghcr.io/xzxuuu/puzzlegpu@sha256:12b45284ff9431205a7596cb2893547ed27749eb9bfb2c860c2c12e6d446bc64` |

## Valid measurements

| GPU | Cloud | Price/hour | Trial seconds | Median orders/s | Median wallets/s |
| --- | --- | ---: | --- | ---: | ---: |
| NVIDIA A40 | Secure | $0.49 | 16.3503, 16.3672, 16.4357 | 6,119,243 | 376,922 |
| NVIDIA L40S | Secure | $1.09 | 7.76759, 7.73155, 7.74774 | 12,926,980 | 796,252 |

Both GPUs completed exactly 100,154,880 admissible orders and 6,169,152
checksum-valid wallet derivations per trial with `no_match`. The L40S measured
2.1125 times the A40 throughput.

## Full-search projection

The two prepared branches total 52,690,176,000 admissible orders. Projections use
median native throughput and exclude image cold-start, retries, and receipt I/O.

| GPU | Exhaustive time | Compute cost | Cost / billion orders |
| --- | ---: | ---: | ---: |
| Secure A40 | 2.392 hours | $1.172 | $0.02224 |
| Secure L40S | 1.132 hours | $1.234 | $0.02342 |

The L40S saves 1.260 hours (75.6 minutes) for approximately $0.062 additional
exhaustive compute cost. If the matching order is uniformly distributed in the
searched sequence, expected time and compute cost to a hit are approximately half
the exhaustive figures, conditional on a match existing in these branches.

## Unsuccessful candidates

- Community RTX 4090 (`$0.34/hour`) started the benchmark image but failed before
  trial 1 with `cudaSetDevice: unknown error`, reproducing the earlier Community
  RTX 3080 Ti host failure. It produced no throughput measurement.
- Secure RTX 4090 (`$0.74/hour`) became unavailable between the live catalog read
  and Pod creation, so no Pod or charge resulted.
- Secure RTX 5090 (`$0.99/hour`) on a CUDA 12.8 host started the image but failed
  before trial 1. A retry constrained to CUDA 13.0 never started its container
  runtime within the five-minute cost guard. It produced no throughput measurement.
- Secure RTX A4000 and RTX 4000 Ada were unavailable during the tournament.

All created benchmark Pods were deleted, and the final Runpod Pod listing was
`{"pods":[]}`.

## Exact-runtime acceptance

The optimized `sm_89` runtime is pinned at:

`ghcr.io/xzxuuu/puzzlegpu@sha256:2e5a44a98a214643ea6cf0197a1fd40b0e0bccff5fc0a7eba6cced4833a1a5fe`

The acceptance overlay built from that exact digest is pinned at:

`ghcr.io/xzxuuu/puzzlegpu@sha256:5098b82092a4ff3b9e84bec0aaef2456475be4e7c88f22aa6fea854fafc641e2`

Build: <https://github.com/xzxuuu/gpu-runner/actions/runs/34868058231>

On 2026-09-14, the acceptance overlay ran on a Secure NVIDIA L40S in `OC-AU-1`
with CUDA 13.2, driver 595.91.07, and 46,068 MiB reported VRAM. The sanitized
public endpoint returned `PASS`. The acceptance workload started at 16:27:25Z and
finished at 16:27:58Z. The ephemeral Pod was then deleted, and the final Runpod
Pod listing was `{"pods":[]}`.

## Decision

Use a Secure L40S with the native `sm_89` runtime for the time-sensitive real run.
The A40 is the measured cost-minimum fallback, but its $0.062 projected saving is
not worth 75.6 additional minutes when the possible reward is nearly $20,000.
Do not use Community hosts for the real inputs: two different Community GPU types
failed CUDA device initialization, and a matching receipt is private-key-equivalent.

The exact `sm_89` runtime passed acceptance on the selected L40S. The original
tournament rate below is superseded by the tuned launch geometry and encrypted
production canary documented next.

## Launch-parameter tuning and production promotion

The exact L40S runtime was tested across nine launch geometries, three trials per
geometry, with identical counters in every trial:

| Setting | Median seconds | Median orders/s |
| --- | ---: | ---: |
| 16 tasks / 1,048,576 | 7.66846 | 13,060,625 |
| 16 tasks / 4,194,304 | 6.59976 | 15,175,534 |
| 16 tasks / 8,388,608 | 6.41855 | 15,603,973 |
| 64 tasks / 1,048,576 | 7.79319 | 12,851,590 |
| 64 tasks / 4,194,304 | 6.51341 | 15,376,720 |
| **64 tasks / 8,388,608** | **6.30708** | **15,879,754** |
| 256 tasks / 1,048,576 | 7.71767 | 12,977,347 |
| 256 tasks / 4,194,304 | 6.49848 | 15,412,047 |
| 256 tasks / 8,388,608 | 6.90762 | 14,499,196 |

The promoted 64/8M setting is about 21.6% faster than conservative 16/1M in the
same run. The 256/8M trials were less stable, so that geometry was not selected.

Final acceptance overlay:
`ghcr.io/xzxuuu/puzzlegpu@sha256:80b3bc98e5a45dd74bc27f4b14da9c3b63e4ce65bf7f094a6389ca0e916dd0c9`.
It passed on a Secure L40S after promotion, including a planted match beyond both
task-batch and capacity-chunk boundaries.

Final production overlay:
`ghcr.io/xzxuuu/puzzlegpu@sha256:94a5f6b16e45e66a856965499a76a20e14d1816070e4cb7a218d2c04af31e5b1`.
Its encrypted synthetic canary completed 100,154,880 orders and 6,169,152
checksum-valid candidates in seven worker seconds. The CMS bundle was decrypted
only locally and independently audited as a complete negative.

At the tuned median, the prepared 52,690,176,000-order search projects to about
55.3 minutes and `$1.01` of idealized L40S compute at `$1.09/hour`. The operator
ceiling is `$3` to cover cold starts and one interrupted-shard replay; crossing it
requires stopping and diagnosing rather than silently spending onward.

## Real-run result

The staged production run completed on 2026-09-14. Base enumerated exactly
36,224,496,000 orders in 2,343 worker seconds; assurance addition enumerated exactly
16,465,680,000 in 1,063 worker seconds. Local audits accepted all six shards, counted
3,293,193,898 checksum-valid candidates in total, and found no match. The two rates,
approximately 15.46M and 15.49M orders/second, agree with tuning.

Both bundles remained encrypted in transit, were decrypted only locally, and were
audited twice. Both Pods and the temporary volume were deleted; final inventory was
empty. Approximate GPU allocation cost was `$1.08`, below the `$3` ceiling.

## RTX 4090 promotion and corrected G5 result — 2026-09-15

The corrected G5 build passed host CI, CUDA compilation/CTest, and physical
acceptance on a Secure RTX 4090 with CUDA 13.0. The immutable images were:

- acceptance: `ghcr.io/xzxuuu/puzzlegpu@sha256:d66cc2be2bacc4c9eca52ebd526c350ad5e59ad9adf885fc11b24288602f0d14`
- production: `ghcr.io/xzxuuu/puzzlegpu@sha256:562942e6762812077cd8ed5fa98fb5e1315da91ae82a147f942ce50f5999e873`

At the live Secure price of `$0.74/hour`, the production image's synthetic canary
enumerated 100,154,880 orders in seven worker seconds, or approximately 14.31M
orders/second. This was faster and materially cheaper per order than the earlier
L40S full-run measurement, so the already-pulled 4090 Pod was restarted into the
real G5 branch.

The corrected G5 search completed all 1,278 shards in 8,476 worker seconds. It
enumerated exactly 127,436,198,400 orders, including 7,964,773,362 checksum-valid
candidates, at an aggregate rate of approximately 15.03M orders/second. No match
was found. Idealized worker compute was `$1.742`; cold image pull, acceptance, and
canary time were additional. The encrypted bundle hash is
`f4f2e7adaf5bde83fb811a5be018107bcd6a7c3e8587ce0fc4aa7ba85b4de9f8`.

The CMS bundle was downloaded before teardown, decrypted only locally, and every
receipt was independently audited against `manifest_afcf8a89f985f58151ec4be0`.
The production Pod was deleted immediately after the audit; final Pod and network
volume inventories were both empty.

## Cross-source repeated-`there` G5 result — 2026-09-15

The corrected repeat-aware build passed host CI, CUDA CI, and physical acceptance
on a Secure RTX 4090. The immutable acceptance and production images were:

- acceptance: `ghcr.io/xzxuuu/puzzlegpu@sha256:7c8fa30736a77edcbec33ae587d4a6abc2d315f59b033d5208e2c12c992e7a8a`
- production: `ghcr.io/xzxuuu/puzzlegpu@sha256:90926ebf33bd525523429a6586cc74eefcdb9a30d17d5334934f3d2779a9d7d2`

The first production allocation, a Secure RTX 4090 in EUR-IS-2 at `$0.74/hour`,
never started the container: system logs ended in repeated registry
`unexpected EOF` errors while pulling the image. It was terminated without
enumerating any search orders. A fresh capacity check preceded a retry on a
Secure L40S in US-MO-1 at `$1.09/hour`.

The L40S completed all 15 shards in 101 worker seconds, enumerating exactly
1,437,004,800 unique anchored orders and 89,807,250 checksum-valid candidates
at approximately 14.23M orders/second. No match was found. Idealized worker
compute was approximately `$0.031`. The encrypted bundle hash is
`9ba4842aad3fb895efe6f988297a6bc6fad811cacea8d57ef92e15e8f348de2e`.

The CMS bundle was downloaded before teardown, decrypted only locally, and every
receipt independently audited against `manifest_ef82a0b8d4bec1b958c7d146`.
Both production allocations were deleted after their definitive outcomes.

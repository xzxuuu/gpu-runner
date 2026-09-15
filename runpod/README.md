# Runpod production deployment

This directory contains the exact Runpod overlays used to accept, tune, and run
PuzzleGPU. Credentials and the receipt private key must never be committed here.

## Promoted artifacts (2026-09-14)

All images are private `linux/amd64` GHCR images. Always launch by digest.

| Role | Immutable image |
| --- | --- |
| accepted `sm_89` runtime | `ghcr.io/xzxuuu/puzzlegpu@sha256:2e5a44a98a214643ea6cf0197a1fd40b0e0bccff5fc0a7eba6cced4833a1a5fe` |
| final acceptance overlay | `ghcr.io/xzxuuu/puzzlegpu@sha256:80b3bc98e5a45dd74bc27f4b14da9c3b63e4ce65bf7f094a6389ca0e916dd0c9` |
| tuning overlay | `ghcr.io/xzxuuu/puzzlegpu@sha256:ca69ae20e34323f4fd4b4dc17b96367091296ccdd97d46febba1b783fc23629f` |
| final production overlay | `ghcr.io/xzxuuu/puzzlegpu@sha256:94a5f6b16e45e66a856965499a76a20e14d1816070e4cb7a218d2c04af31e5b1` |
| ordered-rail `sm_89` runtime | `ghcr.io/xzxuuu/puzzlegpu@sha256:a3aa57ade269b00bf91d701cf6a2ab66a737222085f88761b7e664a36411aad1` |
| ordered-rail acceptance overlay | `ghcr.io/xzxuuu/puzzlegpu@sha256:1b249b8787cf0d549a34473cc0fe8c2bd67bfb3a742ab8fa98fc9fbdac7997c9` |
| ordered-rail production overlay | `ghcr.io/xzxuuu/puzzlegpu@sha256:c576fd085240123caaeb342aee48c646878e150b9d302aa12695e8ca77713191` |

The overlay build is GitHub Actions run
[34871676699](https://github.com/xzxuuu/gpu-runner/actions/runs/34871676699).
The private Runpod registry credential ID is `cmu1d9seg002q14mi20thbc7o`.

Use one Secure NVIDIA L40S. The live price at final acceptance and canary was
`$1.09/hour`; re-read it immediately before every launch. Secure A40 is the
measured fallback. Do not use Community hosts for real inputs: two Community GPU
types failed CUDA device initialization during this campaign.

## Evidence gates

The final acceptance overlay passed on an L40S with CUDA 13.0:

- native host/device crypto vectors;
- complete negative CPU/GPU counter agreement;
- an ordinary planted match;
- a planted match in task 20, beyond both a 16-task batch boundary and a
  1,048,576-order capacity boundary;
- exact CPU reconstruction of task ID, permutation rank, entropy, mnemonic, and
  Ethereum address.

The production overlay then passed an encrypted canary on an L40S in `US-NC-1`
with CUDA 13.2. It completed 100,154,880 orders in seven worker seconds using
`batch_tasks=64` and `capacity=8388608`. Local decryption and an independent
audit confirmed 6,169,152 checksum-valid candidates and zero matches. Public
output contained only sanitized metadata and encrypted receipts.

All acceptance, tuning, and canary Pods were deleted. The final account check
returned zero Pods and zero network volumes.

## Completed real run (2026-09-14)

Both prepared branches ran sequentially on Secure L40S/CUDA 13.0 in `EU-NL-1`
using the final production digest and a temporary 10 GB Standard network volume.
Each encrypted bundle was collected, decrypted locally, and audited twice before
its Pod and the volume were deleted.

| Branch | Worker seconds | Orders | Checksum-valid | Result |
| --- | ---: | ---: | ---: | --- |
| `base` | 2,343 | 36,224,496,000 | 2,264,057,374 | verified no match |
| `assurance-addition` | 1,063 | 16,465,680,000 | 1,029,136,524 | verified no match |
| **total** | **3,406** | **52,690,176,000** | **3,293,193,898** | **verified no match** |

Worker rates were approximately 15.46M and 15.49M orders/second. Allocation was
about 59.5 minutes across both Pods, approximately `$1.08` at `$1.09/hour`, plus
negligible storage. Ciphertext SHA-256 values are
`ffc40ae8e71c7a027efc7197040cdd8c76bff3bb9d56ce79dccc325f5d989683`
for base and `a827d26879f1d2f13b9d1563bd8b6e074dcfb8086642e2bcbb7f5b1d07659381`
for the addition. The final Runpod inventory was empty.

## Completed ordered-rail run (2026-09-14)

The strongest untested neighbor from the assumption lattice—the expanded-blog
plus expanded-video monotone 6+6 interleaving—was implemented as a dedicated
compact CUDA ordinal model. This avoids expressing the rail as free permutations
and therefore avoids paying for candidates outside the stated hypothesis.

The acceptance overlay passed both a checksum-valid planted match beyond the
1,048,576-candidate capacity boundary and an independently counted 100,000-path
negative interval on Secure L40S/CUDA 13.0. The production run then completed all
eight shards in 71 worker seconds:

| Model | Paths | Checksum-valid | Shards | Result |
| --- | ---: | ---: | ---: | --- |
| ordered two-sided expanded rail | 807,288,405 | 50,448,661 | 8/8 | verified no match |

The model ID is `rail_06aac737d535dc36aa765780`, the plan ID is
`railplan_ebb895a2e3a0ce82c4c7a103`, and the encrypted receipt bundle SHA-256 is
`a283818e3c00258f3d00ff14b0b4c4c84a41aa10f2704586f797c078f0c3d169`.
Collection plus a second independent local audit agreed exactly. The local result
is ignored under `work/collected-real-ordered-rail-20260914`. Its Pod and temporary
volume were deleted; the final Runpod inventory returned zero Pods and zero
network volumes.

## Prepared production branches

The current production overlay selects exactly one job at build time. The three
visual-channel branches below completed with independently audited no-match
results:

| Priority | Branch | Manifest | Novel word multisets | Orders | Shards |
| ---: | --- | --- | ---: | ---: | ---: |
| 1 | `video-channel-visual-spoken` | `manifest_52642d14bab47f4942454698` | 43,200 | 15,676,416,000 | 158 |
| 2 | `video-channel-visual-two` | `manifest_df1cb5a8718efb02e1ef2b51` | 43,200 | 15,676,416,000 | 158 |
| 3 | `video-channel-visual-one` | `manifest_e90e4e4227a514e4ad7119e3` | 50,400 | 18,289,152,000 | 184 |

The two evidence-faithful branches treat `possible` and `win` as literal
spoken evidence. They are disjoint from each other; exact subtraction also
removes all retained local evidence and every completed production manifest:

| Priority | Branch | Manifest | Novel word multisets | Prior overlaps removed | Orders | Shards |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| completed | `video-channel-spoken-two` | `manifest_9a267833308b1ab8c0266a7b` | 4,320 | 0 | 1,567,641,600 | 16 |
| completed | `video-channel-spoken-one` | `manifest_c61a7498d0abd004db0c89bb` | 13,928 | 6,232 | 5,054,192,640 | 51 |

`video-channel-spoken-two` completed on Secure L40S/CUDA 13.0 in 107 worker
seconds. Both independent local audits agreed on 97,977,292 checksum-valid
candidates and zero matches. Its encrypted receipt SHA-256 is
`760e2bb12a4c7d30175bd11470eceacb1c42487cf724a60015d171e8e1391571`.
The Pod was deleted immediately after collection and live inventory returned
zero Pods.

`video-channel-spoken-one` then completed on Secure RTX 4090/CUDA 13.0 in
320 worker seconds. Both independent local audits agreed on 315,892,274
checksum-valid candidates and zero matches. Its encrypted receipt SHA-256 is
`c5769f514f8618e39b7f635256243cd4bf7e2d35328560484eb38b7788ab45a2`.
Its Pod and temporary EU-RO-1 volume were deleted immediately after verification.

The default is now `video-channel-spoken-one`. The image branch marker must
equal the selected `PUZZLEGPU_BRANCH`; the entrypoint rejects mismatches and
completed manifest IDs. The superseded `win` and `possible` hook drafts are not
deployment choices.

The exact `finished -> finish` title-hook closure subsequently completed on
Secure L40S/CUDA 13.0: 47/47 shards, 4,670,265,600 orders, 291,902,227
checksum-valid candidates, and zero matches in 315 worker seconds. Its encrypted
receipt SHA-256 is
`108957cfa369021399c5ac0bd8dda614c4c80d74cb4d4a5fe4a32b5295c81542`.
This closes the strongest remaining direct title sensitivity despite uncertainty
about overlap with an unauditable historical upstream run.

The most recent completed single-job branch is retained for audit:

| Branch | Manifest | Novel word multisets | Orders | Shards |
| --- | --- | ---: | ---: | ---: |
| `winter-frontier` | `manifest_4e1f968117e18dfce001f105` | 29,707 | 10,780,076,160 | 109 |

It fixes `winter` from the description hook and searches both its literal 6/6
allocation and a bounded `possible <- impossible` video sensitivity. The exact
coverage matrix is [word-coverage-winter.md](../docs/word-coverage-winter.md).
Historical plans other than this completed predecessor are deliberately excluded
from the image and its build context.

This branch completed negative on 2026-09-15: 109/109 shards,
10,780,076,160 orders, and 673,734,903 checksum-valid candidates in 746 worker
seconds. The encrypted evidence hash is
`338f29e0945a892ef3499f6d7b7ab003690c3989c05782696be7ddceb18291ca`.
It is recorded as `run_9fc39c8a0bb81ac54af76c0f` and the production
entrypoint now rejects it through the completed-work ledger.

The production image contains deterministic, build-time generated plans:

| Branch | Manifest | Orders | Shards |
| --- | --- | ---: | ---: |
| `base` | `manifest_4a549ffa135581f453639777` | 36,224,496,000 | 4 |
| `assurance-addition` | `manifest_e5035e6769564cc48ba2ac18` | 16,465,680,000 | 2 |
| `ordered-rail` | `railplan_ebb895a2e3a0ce82c4c7a103` | 807,288,405 | 8 |

The completed branches above are retained for audit but a rebuilt production
image rejects their IDs through the completed-run gate. The next novel,
fixed-anchor sensitivity is prepared separately:

| Branch | Manifest | Novel word multisets | Orders | Shards |
| --- | --- | ---: | ---: | ---: |
| `literal-repeat-base` | `manifest_5a6e208e6a1899c62be62c70` | 8,333 | 1,511,939,520 | 16 |
| `literal-repeat-assurance-addition` | `manifest_9a3c5e10af858249f22ddac3` | 3,025 | 548,856,000 | 6 |

Both lock `dutch@1`, `fog@5`, and `parrot@12`, require `fiber` and `fork`,
retain an exact 6-blog/6-video split, and test the sole repeated identity on
the literal surfaces: one `there` occurrence from each source. The base universe
contained 9,075 multisets; 742 already-completed legacy multisets were removed.
The assurance branch requires `also` and had no prior overlap. At the measured
15.48M orders/second, their combined 2,060,795,520 orders project to about 133
worker seconds, or approximately `$0.04` at the historical `$1.09/hour` L40S
price. Re-read the live price before provisioning.

Run `base` first. Run `assurance-addition` only if base finishes negative.
At the tuned median of 15,879,754 orders/second, exhaustive native time is about
38.0 minutes for base, 17.3 minutes for the addition, and 55.3 minutes total. At
`$1.09/hour`, idealized compute is approximately `$0.69`, `$0.31`, and
`$1.01`. Use `$3` as the operator ceiling for a clean sequential run; stop
and diagnose before crossing it.

## Production launch contract

The next prepared job is `multi-path-evidence`, manifest
`manifest_71ebe127c63f18cf08e371d6`. It preserves the exact 31,118-task,
11,292,099,840-order evidence frontier used for the completed default, index-one,
and Atomic-master searches, while excluding those three completed paths. Each
checksum-valid mnemonic is converted to a BIP39 seed once, then checked against
six manifest-bound BIP44 paths: account 1, change 1, and address indices 2–5.
The native `MATCH` protocol carries the exact winning path and the independent
CPU auditor rejects missing, unknown, or incorrectly derived path attribution.

Do not launch production from a host-only estimate. First run the acceptance
overlay, which plants its hit on the fourth path, then measure 1-, 4-, and 8-path
negative fixtures on the intended GPU. Production proceeds only when the six-path
projection, including startup and collection margin, is at most `$1.00`.

Before provisioning anything, run the completed-work gate against every stable
identifier in the proposed job. A duplicate exits with status 2 and must not be
launched:

```bash
.venv/bin/python scripts/check_completed_runs.py \
  --reject-plan railplan_ebb895a2e3a0ce82c4c7a103 \
  --reject-model rail_06aac737d535dc36aa765780 \
  --reject-assumption H-HOTZ-ORDER-BOTH-EXPANDED
```

The content-addressed ledger is [completed-runs.json](../runs/completed-runs.json).
Add a run only after encrypted evidence has been collected locally and independently
audited as complete. This gate complements the broader assumption lattice, which
tracks conceptual overlap beyond artifacts produced by this GPU runner.

Create one private Standard network volume in the selected L40S data center and
mount it at `/workspace`. Create one Pod from the production digest with:

```text
PUZZLEGPU_BRANCH=base
PUZZLEGPU_BATCH_TASKS=64
PUZZLEGPU_CAPACITY=8388608
PUZZLEGPU_RESULT_PORT=8000
PUZZLEGPU_RUN_DIR=/workspace/base-run
PUZZLEGPU_MAX_RUN_SECONDS=2400
PUZZLEGPU_RESULT_TTL_SECONDS=300
```

Use a 10 GB ephemeral disk, expose only `8000/http`, disable SSH and Jupyter,
request exactly one Secure L40S, and constrain CUDA to an available 13.x version.
The volume makes completed receipts resumable. Use a distinct run directory for
`assurance-addition`.

`PUZZLEGPU_MAX_RUN_SECONDS` is a container-enforced compute limit (60–14,400
seconds). `PUZZLEGPU_RESULT_TTL_SECONDS` is a bounded publication grace period
(30–1,800 seconds). PID 1 exits when that period ends; there is no infinite result
server. These are fallback controls, not a substitute for the external terminator.

The entrypoint publishes only:

- `RESULT`: `COMPLETE` or `ERROR`;
- `status.json`: branch, timing, launch geometry, and outcome;
- `summary.json`: aggregate counts;
- `receipts.cms` and `receipts.cms.sha256`: encrypted receipts.

The recipient certificate is [receipt-recipient.pem](receipt-recipient.pem). Its
SHA-256 fingerprint is
`30:0F:76:EE:C9:0B:59:96:7C:14:C4:17:CA:50:38:17:5C:FE:08:C3:7F:D0:85:08:DF:7D:80:00:AC:E8:8F:1A`
and it expires on 2036-09-11. The private key is intentionally ignored at
`work/private/receipt-decryption-key.pem`; back it up offline before launch and
never upload it to Runpod.

Launch the local supervisor immediately after Pod creation. It polls, collects,
audits, and calls Runpod's Pod DELETE endpoint in a `finally` block on success,
audit failure, timeout, or interruption:

```bash
RUNPOD_API_KEY='local-restricted-key' .venv/bin/python scripts/runpod_supervisor.py \
  --pod-id POD_ID \
  --base-url "https://POD_ID-8000.proxy.runpod.net" \
  --key work/private/receipt-decryption-key.pem \
  --job work/literal-base-production \
  --output work/collected-base-YYYYMMDD \
  --hourly-price 1.09 \
  --ceiling-usd 0.75
```

The API key stays on the operator machine and must never be injected into the Pod
or written to the repository. The supervisor computes the hard deadline as
`floor(ceiling_usd / hourly_price * 3600)` and unconditionally attempts deletion.
The bounded in-container result server limits exposure and retry behavior; physical
testing proved that PID 1 exit alone does not release a Runpod Pod, so it is not a
billing control.

Accept no result unless this prints `"status": "verified"`, its manifest and
counts agree with the table, every shard is complete, and the CPU audit succeeds.
For a match, disconnect public access, secure the local receipt, and independently
verify/sweep using a trusted wallet workflow. Never paste a mnemonic into chat,
logs, or support.

Delete the Pod after verified collection. Keep the volume until the result exists
in two secure places and audit has been repeated; then delete it and confirm both
Pod and volume lists are empty.

## Stop conditions

Stop instead of continuing when:

- live GPU, image digest, CUDA, manifest, or price differs from the launch record;
- status is incomplete, ciphertext hash differs, decryption fails, or audits differ;
- completed-shard throughput is below 12 million orders/second without explanation;
- the checksum-valid ratio is materially far from 1/16;
- the machine-enforced or supervisor deadline is reached, a shard repeatedly
  restarts, or the Pod is allocated
  without useful progress for five minutes.

See [BENCHMARKS.md](BENCHMARKS.md) for tournament and tuning evidence.

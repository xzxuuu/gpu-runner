# Production architecture review — 2026-09-14

## 2026-09-15 video-channel addendum

A live reconciliation with `floflo777/open-crypto-puzzles` found a genuinely
new input channel before another paid launch. Issue 18 contributed five
contextual on-screen portfolio words (`atom`, `link`, `basic`, `token`,
`dash`) and two useful literal spoken signals (`possible`, `win`). The three
new production candidates preserve the fixed anchors, required `fiber` and
`fork`, exact 6+6 source allocation, distinct identities, and free order.

They are deliberately disjoint by selection rule and have zero multiset
overlap with every compatible locally retained search:

| Priority | Branch | Manifest | Novel multisets | Orders | Shards | L40S kernel projection* |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | `video-channel-visual-spoken` | `manifest_52642d14bab47f4942454698` | 43,200 | 15,676,416,000 | 158 | 18.1 min |
| 2 | `video-channel-visual-two` | `manifest_df1cb5a8718efb02e1ef2b51` | 43,200 | 15,676,416,000 | 158 | 18.1 min |
| 3 | `video-channel-visual-one` | `manifest_e90e4e4227a514e4ad7119e3` | 50,400 | 18,289,152,000 | 184 | 21.1 min |

\*At the completed winter run's approximately 14.45M orders/second; excludes
cold pull and provisioning. At the historical $1.09/hour L40S rate, idealized
kernel costs are about $0.33, $0.33, and $0.38. These are not live quotes.

The earlier hook drafts are not launchable: `finish` has historically reported
coverage in upstream R1/R1b, while the `win` and `possible` drafts used obsolete
substring provenance. They remain content-addressed preparation records only.

The 2026-09-09 upstream oracle began deriving invalid-checksum phrases after a
different puzzle used one. That does not silently change this runner's contract:
Guntis described a MetaMask recovery phrase, and MetaMask documents invalid
recovery phrases as errors. The paid primary lane therefore retains the BIP39
checksum gate. A no-checksum sensitivity would cost approximately 16 times as
many PBKDF2/address derivations and requires a separate manifest, acceptance
campaign, and explicit budget decision.

The production workflow now takes an allow-listed job choice and defaults to
the first branch. The Docker build context includes only the completed winter
artifact and these three prepared video-channel artifacts; it still excludes
all other historical plans. No paid launch is authorized by a successful image
build alone: fresh Runpod capacity, CUDA compatibility, price, and a stated
ceiling remain mandatory.

## 2026-09-15 winter-frontier addendum

The next image is now a single-job overlay. The former production Dockerfile
embedded every completed manifest (about 186 MB) and generated legacy plans at
build time. That increased the transfer surface, made cold-pull failures more
expensive, and allowed an operator to select stale branches. The replacement:

- copies only `plans/winter-frontier` (about 12 MB) after the immutable runtime;
- bakes an exact `winter-frontier` branch marker and rejects a mismatched launch;
- retains the content-addressed completed-manifest rejection gate;
- excludes all historical plan directories from the Docker build context; and
- keeps result encryption, exact counters, shard receipts, and local audit unchanged.

The manifest is `manifest_4e1f968117e18dfce001f105`: 29,707 novel canonical
multisets, 10,780,076,160 anchored orders, and 109 roughly 100-million-order
shards. Exact subtraction removed 26,843 already-completed multisets. The
source-balanced model fixes literal `winter` and includes a separate allocation
for `possible` extracted from the conspicuous video phrase “not impossible.”
It does not promote `finish` or short `win`; those remain separate lower-priority
substring sensitivities so this run has a clean interpretation.

At the measured 14.23M orders/second from the latest L40S run, kernel time is
about 12.6 minutes. Provisioning and a cold pull are not included. Re-run
acceptance against the newly published image digest and obtain fresh capacity
and price immediately before any paid launch.

The gated execution then completed on Secure L40S/CUDA 13.0. Acceptance passed
against digest `e1234d855c5e96c9013fb063ae8d06a02abb4526a06759f11544e40de9ea4f03`.
Production digest `4753d9709acd90673dd8d4b33b940905cb64a20a4f992c9f3eb1f4414ec1b86e`
completed all 109 shards in 746 worker seconds: 10,780,076,160 enumerated,
673,734,903 checksum-valid, zero matches. The encrypted bundle SHA-256 is
`338f29e0945a892ef3499f6d7b7ab003690c3989c05782696be7ddceb18291ca`.
Collection and a second local audit agreed exactly. Both temporary Pods were
terminated and final Runpod inventory was empty.

## Verdict

The runner is ready for a staged, single-L40S real run: run the four-shard base
branch first, collect and independently audit it, and start the two-shard assurance
addition only after a verified base negative. It is not appropriate to scale out
before that first real branch demonstrates expected throughput and durable receipt
recovery.

This verdict covers correctness and cost containment in the runner. It does not
assert that the input hypothesis is likely to contain the target or that exhaustive
coverage guarantees a reward.

## Data and control flow

```text
literal source snapshot
  -> canonical manifest (content ID + exact expected orders)
  -> deterministic plan (content-addressed, complete, disjoint shards)
  -> digest-pinned sm_89 production image
  -> CUDA enumeration and CPU reconstruction of any hit
  -> create-only receipts on a private network volume
  -> local public-key encryption on the Pod
  -> sanitized HTTP metadata + CMS ciphertext
  -> offline-key local decryption
  -> independent manifest/plan/receipt audit
```

No negative result is authoritative merely because the process exited normally.
Acceptance requires complete receipt coverage and exact enumerated counts. No match
is authoritative merely because the GPU reported an address: Python reconstructs
the candidate from task and rank and repeats BIP39/BIP32/address derivation.

## September 10 review disposition

The useful findings from `review-2026-09-10` are incorporated:

| Finding | Current disposition |
| --- | --- |
| planted-witness gate could false-pass | fixed; exact task/rank/entropy/mnemonic/address verification |
| acceptance did not exercise later batches/chunks | fixed; task 20 and checksum-valid rail ordinal 1,354,268 cross boundaries |
| cloud worker repeatedly loaded full manifest | fixed; worker initializes once and tested resume skips native execution |
| model alternatives needed evidence bounds | literal retained catalogue is base; assurance-only additions remain separate |
| circular source-order expansion | tested negative and intentionally excluded |
| GPU scale/cost estimates needed physical data | A40/L40S tournament plus 27-trial L40S tuning sweep |
| large monolithic work risks retry waste | base is four shards; addition is two; deterministic receipt resume |

Older speculative ideas were not imported merely because they were present in the
review. In particular, the circular-source-order model had negative evidence, and
merging assurance additions into the base would delay the higher-priority literal
coverage.

The later assumption-lattice review identified one materially different, still
evidence-bounded neighbor: preserve monotone order within both expanded source
streams while choosing exactly six occurrences from each. It was not safe to map
that model onto the generic free-permutation engine, so it received a dedicated
ordinal decoder shared by a Python reference and a compact CUDA representation.
That model has now completed negative over all 807,288,405 paths.

## Correctness review

- Manifests, shards, plans, bundles, and receipts use canonical content-derived IDs.
- Full-plan validation rejects omissions, duplicates, overlaps, tampering, unsafe
  names, and count disagreement before execution.
- GPU compaction is chunk bounded; a full buffer cannot silently discard candidates.
- Negative receipts require the independently expected enumeration count.
- Match receipts require exact CPU reconstruction and derivation.
- Existing receipts are revalidated before resume and writes are create-only.
- The final acceptance image passed ordinary match, boundary match, negative
  CPU/GPU agreement, audit, and native crypto tests on the selected architecture.
- The final production image passed the encrypted external collection path and a
  second local audit with exact counters.
- Ordered-rail acceptance covers a planted checksum-valid hit beyond a capacity
  boundary plus an exact negative interval. Its production receipts bind model,
  plan, shard interval, native binary hash, counters, and CPU-verified hit data.

## Performance and cost review

- L40S is the EV choice: measured throughput substantially exceeds A40 while the
  projected exhaustive compute premium was only cents.
- The promoted 64-task/8M geometry measured 15,879,754 orders/second, about 21.6%
  above conservative 16-task/1M in the same sweep.
- The largest tested geometry was rejected because its trial variance was worse.
- The 52,690,176,000-order total projects to 55.3 native minutes and about $1.01 at
  $1.09/hour. The $3 ceiling accommodates cold start and one replay without turning
  transient trouble into unbounded spend.
- Ten-billion-order shard targets project to roughly ten-minute checkpoints on L40S,
  limiting interruption loss while keeping receipt overhead negligible.

## Confidentiality review

- The production image and registry are private.
- The public endpoint contains no plaintext receipt, mnemonic, entropy, target,
  manifest body, run log, or audit log.
- Authoritative receipts are encrypted to a pinned certificate before exposure.
- The decryption key remains outside Git and Runpod, with local mode 0600.
- Downloads are size bounded; ciphertext is hash checked; tar members are restricted
  to flat regular JSON files created with mode 0600; and decrypted receipts must pass
  the independent audit.
- A match is private-key-equivalent. It must be verified and swept from a trusted
  local wallet environment, never handled through provider consoles or chat.

## Resilience and operations review

### 2026-09-15 cost-containment correction

The former production entrypoint wrote a complete encrypted result and then
`exec`'d an unbounded Python HTTP server. Consequently, a missed operator cleanup
left an idle L40S allocated after useful work ended. The stated dollar ceiling was
procedural rather than machine-enforced.

The corrected design has three independent bounds:

- `timeout` terminates CUDA work at `PUZZLEGPU_MAX_RUN_SECONDS`;
- the sanitized result server exits after `PUZZLEGPU_RESULT_TTL_SECONDS` instead
  of serving forever (an exposure bound, not a billing release); and
- `runpod_supervisor.py` owns the exact Pod ID and calls the Runpod DELETE endpoint
  in `finally`, whether collection succeeds, fails, times out, or is interrupted.

The supervisor's API credential remains local. Receipts remain recoverable from
the network volume if termination precedes collection. Future paid launches are
no-go unless the bounded image passes CI and physical lifecycle validation and the
external supervisor is already armed with a deadline derived from the live price.
Physical lifecycle testing confirmed that PID 1 exit can leave the Pod resource in
`RUNNING`; only the authenticated termination path is accepted as the cost control.

- A private network volume supplies cross-Pod receipt durability.
- A restart with the same branch, manifest, plan, and run directory revalidates and
  skips completed shards; an interrupted shard repeats from its start.
- Base and addition use distinct volume paths to prevent cross-manifest receipt mix.
- Image digest, manifest ID, live GPU/CUDA/price, start time, and Pod ID belong in
  the launch record.
- The operator must collect and audit before deleting the Pod, retain the volume
  until there are two secure copies, then delete and verify an empty resource list.

## Residual risks and mandatory launch checks

1. Runpod stock, price, driver, and data center are dynamic. Re-read all four at
   launch and abort on an unaccepted GPU or incompatible CUDA host.
2. The private key is a single recovery dependency. Make an offline backup and
   verify that its public certificate fingerprint matches the image before spending.
3. A network volume is provider-held plaintext storage while mounted. It is private,
   but the threat model still assumes provider control of the worker; minimize its
   lifetime and never place the offline decryption key there.
4. The HTTP ciphertext checksum detects transfer corruption, not a malicious
   replacement by itself. Final trust comes from the content-addressed local audit.
5. Throughput projections exclude allocation and image-pull delay. The five-minute
   no-progress stop and $3 ceiling are mandatory.
6. No current in-shard checkpoint exists. A hard interruption can replay up to one
   approximately ten-minute shard; this is reflected in the ceiling.

## Go/no-go gate

Go only when the private key has a tested offline backup, a fresh Standard volume is
mounted, live L40S price is recorded, the exact production digest is selected, and
the operator is actively monitoring the five-minute no-progress and $3 ceilings.
After the base branch, require a locally verified receipt set before proceeding.

## Post-review execution

The gated run completed on 2026-09-14. Base and assurance addition covered all six
shards and all 52,690,176,000 planned orders. Two local audits agreed on
3,293,193,898 checksum-valid candidates and zero matches. Worker time was 3,406
seconds, and approximate GPU allocation cost was `$1.08`. Both Pods and the
temporary network volume were deleted; final inventory was empty. This closes the
execution risk assessed here but does not expand the searched model beyond the two
evidence-bounded literal branches.

The subsequent ordered two-sided expanded rail also completed on 2026-09-14:
807,288,405 paths, 50,448,661 checksum-valid derivations, eight of eight shards,
zero matches, and 71 worker seconds. The encrypted bundle and two local audits
agreed. Its Pod and temporary volume were deleted, leaving the Runpod inventory
empty. The assumption lattice now records this cell as a certified negative.

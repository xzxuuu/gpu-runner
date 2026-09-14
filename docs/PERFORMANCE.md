# Performance, sizing, and cost

## Measure the pipeline you actually run

PuzzleGPU enumerates admissible orders, then derives wallets only for valid BIP39
checksums. Keep native execution timing separate from complete worker timing.

Each successful `run-cuda` or `run-cloud` invocation emits a JSON completion event
with `worker_wall_seconds`, `executed_orders`, `executed_checksum_valid`,
`executed_shards`, and `resumed_shards`. The cloud timer includes bundle download,
validation, native execution, and receipt uploads. Resumed receipts contribute no
newly executed orders or wallet checks. Divide **executed_orders** by
**worker_wall_seconds** for the worker order rate used in cost estimates.

Receipt `elapsed_seconds` remains native execution time for backward compatibility.
Its rate is useful for tuning but excludes Python startup, validation and cloud I/O.
`engine.shard_wall_seconds_before_checkpoint` additionally measures batch preparation,
native process execution and positive-result verification, excluding receipt writes.
Neither metric includes VM provisioning, image pulls or previous failed attempts;
include those billed costs when comparing complete rental runs.

```bash
puzzlegpu estimate manifest.json \
  --orders-per-second MEASURED_WORKER_ORDER_RATE_PER_GPU \
  --gpus GPU_COUNT \
  --utilization 0.90 \
  --hourly-price PRICE_PER_GPU_HOST_HOUR
```

Utilization should cover only overhead not already included in the measured worker
rate, such as image startup, fleet tail imbalance and retries. Do not blindly apply
the same allowance twice. Rates stated in wallets/second must be converted to
orders/second using the measured checksum ratio (approximately 1/16).

Cloud workers now reuse validated manifests, plans, word indices and native binary
hashes across shards. Unrestricted permutation counts use a closed-form multiset
factorial; positional restrictions still use exact dynamic programming. On the
2026-09-10 local Apple Silicon probe, 1,000-task manifest loading fell from 0.489s
to 0.0128s; a full 99,825-task literal manifest loaded in 1.56s. These are CPU
preparation timings, **not GPU throughput benchmarks**.

## Historical signal, not an acceptance result

Earlier notes in this puzzle repository reported approximately 654,000–758,000 wallet
derivations per second on a rented GPU versus roughly 13,000 locally, about 50–58x.
The original GPU kernel and rented-run records are not present, so this is useful only
as an order-of-magnitude hypothesis. The new kernel must establish its own rates.

For the NSL4 `lake != 8` shape, each task has 322,560 admissible orders and about
20,160 checksum-valid wallet derivations. A rate of 700,000 wallet derivations/s would
process one such task in about 0.03 seconds of crypto, but launch, enumeration, and
batch overhead make tiny-task aggregation essential. This is why native batches group
many equal-factorial tasks and cloud shards contain many tasks.

## GPU selection

The workload is compute-heavy integer hashing and elliptic-curve arithmetic with a
small memory footprint. Large HBM capacity alone does not justify an A100/H100 price.
Benchmark the cheapest available representatives:

- T4: older and often inexpensive; useful baseline.
- A10/A10G: strong general-purpose alternative where available.
- L4/G6/G2: current low-power inference GPU and a sensible first cloud benchmark.
- L40S: more compute at a higher host price.
- A100/H100/H200/B200: consider only if measured price per searched order wins or
  quota/availability makes wall time more important than cost.

The correct comparison is:

```text
cost per billion orders = hourly host price / (order_rate * 3600 / 1e9)
```

Include minimum billing increments, disk, image startup, taxes, and retry waste. Data
egress should be negligible because bundles and receipts are small.

## Scaling

Shards are independent and multi-GPU throughput should be close to linear until:

- there are fewer pending shards than workers;
- task-size variance creates a long tail;
- provider quota or image-pull startup dominates;
- all GPUs share a constrained power/thermal envelope;
- workers use different GPU models but modulo assignment assumes equal speed.

For heterogeneous fleets, use separate worker counts/prefixes and assign explicit
shards by measured size, or add a durable lease queue in a later version. Do not let
two independent modulo populations use different worker counts against the same plan;
that creates overlap and gaps.

## Tuning sequence

1. Pass acceptance with defaults.
2. Benchmark a full representative shard three times.
3. Record median `order_rate` and `wallet_rate`.
4. Observe GPU utilization and memory.
5. Increase `--batch-tasks` if launch overhead is visible.
6. Increase `--capacity` only if larger raw chunks improve utilization and memory has
   comfortable headroom.
7. Build a single-architecture image for the selected GPU.
8. Re-run acceptance and the same shard.
9. Compare cost per billion orders, not only peak throughput.

Never alter arithmetic, compiler fast-math behavior, checksum order, or coverage checks
as a performance shortcut. A faster unverifiable negative has no value.

## Checkpoint economics

If a shard takes `S` minutes and interruptions are uniformly distributed, an
interruption loses roughly `S/2` minutes of compute on average. Smaller shards reduce
loss but increase process, receipt, and object overhead. The practical default of
100 million orders should be recalculated after the first benchmark:

```text
target_orders = measured_order_rate * desired_shard_seconds
```

Round to a multiple of the common task size when possible. Re-plan only before the
production run; a changed plan has different shard identities.


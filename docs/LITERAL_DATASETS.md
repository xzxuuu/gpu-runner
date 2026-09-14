# Literal challenge datasets

The exporter prepares the exact five-sentence-plus-fork model reviewed on
2026-09-10. It does not search wallets or subtract uncertain historical coverage.
Both branches require dutch at 1, fog at 5 and parrot at 12; fiber and fork are
mandatory. Words are distinct, source allocation is six blog/six video, and every
permutation of the other nine positions is included.

| Branch | Tasks | Orders | Default shards |
|---|---:|---:|---:|
| base | 99,825 | 36,224,496,000 | 363 |
| assurance-addition | 45,375 | 16,465,680,000 | 165 |
| all | 145,200 | 52,690,176,000 | 528 |

`assurance-addition` requires `also`; it is disjoint from `base`. Run either
base plus assurance-addition, or all. Do not run all three and call them distinct
coverage. Task identities use the same word-bag labels across branches.

From the runner directory with its dependencies installed:

```bash
python scripts/export_literal_manifest.py --branch base --output work/literal-base --bundle
python scripts/export_literal_manifest.py --branch assurance-addition --output work/literal-assurance-addition --bundle
```

Output directories must not exist. Each export contains a content-addressed
manifest, deterministic complete shard plan, export report and optional compressed
bundle. Source carrier text and assumptions are embedded in manifest metadata.
Counts and CUDA compatibility are checked before bundling. `prepared_not_searched`
is intentionally distinct from a completed negative result.

The prepared local base bundle is about 4.22 MB and the addition about 1.93 MB.
The initial bundles were checked for disjoint word sets and their combined word-bag
digest matches the independently recorded earlier 145,200-set reconstruction.

Run the repaired NVIDIA acceptance gate and a representative CPU/GPU differential
shard before using either bundle for production. Include multiple tasks crossing
native batch and chunk boundaries in physical validation. Retain immutable image
and bundle identities plus all receipts. Use complete-worker timing events for
cost estimation as described in PERFORMANCE.md.

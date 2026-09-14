# Manifest authoring

## Task model

A task is an exact 12-occurrence BIP39 word multiset plus positional constraints.
Positions are one-based. For example:

```json
{
  "family": "example",
  "label": "dutch-fog-parrot-lake-not-eight",
  "words": [
    "dutch", "fiber", "fork", "round", "only", "season",
    "fog", "parrot", "lake", "expect", "can", "also"
  ],
  "anchors": {
    "1": "dutch",
    "5": "fog",
    "12": "parrot"
  },
  "forbidden_positions": {
    "lake": [8]
  }
}
```

The builder computes `expected_orders` and the content-derived `task_id`; callers
must not guess them. In this example nine words move, so the raw space is `9! =
362,880`. Exactly one ninth puts `lake` at position 8, leaving 322,560 admissible
orders.

## Programmatic creation

```python
from pathlib import Path

from puzzlegpu.model import build_manifest, write_json

wordlist = Path("assets/bip39-english.txt")
manifest = build_manifest(
    target_address="0x0000000000000000000000000000000000000000",
    tasks=[task],
    wordlist_path=wordlist,
    metadata={
        "source": "my-search-generator.py",
        "hypothesis": "short human-readable explanation",
        "assumption_lattice": {
            "registry_path": "new/analysis/assumption-lattice.json",
            "registry_sha256": "<64 lowercase hex characters>",
            "assumption_ids": ["H-HOTZ-ORDER-BOTH-EXPANDED"]
        }
    },
)
write_json(Path("work/manifest.json"), manifest)
```

Then validate the serialized result through the same loader used by workers:

```bash
puzzlegpu validate work/manifest.json
```

## NSL adapter

`scripts/export_nsl_manifest.py` imports the existing puzzle task generator rather
than duplicating its hypothesis logic. Its mappings are:

| Family | Local semantics |
|---|---|
| `nsl1` | goat retained, `lake@8` fixed |
| `nsl2` | goat retained, `lake@8` released and forbidden |
| `nsl3` | goat removed, `lake@8` fixed |
| `nsl4` | goat removed, `lake@8` released and forbidden |

Selectors are `all`, `round-winter`, `round-no-winter`, and `winter-no-round`.
Completed source task IDs in the local JSONL ledger are excluded by default, so a
manifest is a snapshot of remaining work at export time. `source_task_id` retains the
old ledger identity even though PuzzleGPU assigns its own semantic task ID.

```bash
scripts/export_nsl_manifest.py \
  --family nsl4 \
  --selector round-no-winter \
  --output work/manifest.json
```

`--assumption-id` is repeatable. The adapter rejects IDs absent from the
registry and copies its content hash into manifest metadata. Add the cell to
the registry before exporting; do not borrow a nearby ID for a changed model.

Re-export immediately before renting compute if the local branch is still running.
Never merge receipts from different manifest IDs even when labels look similar.

## Assumption-lattice provenance

Production manifests should name the exact conceptual cells they test through
`metadata.assumption_lattice`. The registry path is descriptive; the SHA-256 is
the registry's canonical body digest (the registry documents its own digest
contract), and the assumption IDs identify the cells. The loader validates the
shape and canonical IDs, and the entire linkage contributes to `manifest_id`.

Receipts retain `manifest_id`, so no receipt schema duplication is needed. A
complete negative `puzzlegpu audit` reports the linked IDs under
`closed_assumption_cells`. This is a closure claim only when every shard is
present and no match exists.

## Adapting another future search

An adapter should:

1. import the original generator or consume a durable export from it;
2. preserve its original ID in `source_task_id`;
3. emit exactly 12 BIP39 occurrences per task;
4. convert fixed positions to one-based `anchors`;
5. convert negative position rules to `forbidden_positions`;
6. include a plain-language family and label;
7. call `build_manifest`, never hand-author content IDs or counts;
8. create a tiny planted witness using the same transformation;
9. verify that every CUDA task has distinct moving occurrences;
10. record source path, source commit/hash, and selection flags in metadata.

If the hypothesis cannot fit this contract—variable word count, non-empty passphrase,
multiple derivation paths, repeated moving words on CUDA, or a non-permutation search—
extend the versioned schema and both reference implementations. Do not approximate it
with labels or undocumented native flags.

## Identity rules

Task semantic identity includes family, label, words in supplied occurrence order,
normalized anchors, and normalized forbidden positions. `source_task_id` is provenance
and does not affect task identity. Manifest identity includes task records, target,
wordlist, and metadata; changing metadata intentionally creates a new manifest ID.

Canonical JSON is UTF-8, sorted by key, compactly separated, and terminated by one
newline on disk. Validation recomputes all IDs rather than trusting fields.

## Constraints rejected before execution

- fewer or more than 12 occurrences;
- non-BIP39 words;
- absent anchor occurrences;
- anchors outside positions 1 through 12;
- an anchor forbidden at its own position;
- forbidden rules for words absent from the task;
- duplicate forbidden positions;
- a task with zero admissible orders;
- supplied count or content ID disagreement;
- noncanonical target, wordlist hash mismatch, passphrase, path, language, or network.

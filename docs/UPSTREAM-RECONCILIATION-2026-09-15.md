# Upstream evidence reconciliation — 2026-09-15

Before launching the prepared hook sensitivities, the live
`floflo777/open-crypto-puzzles` Guntis folder was reconciled against this
repository. The audit used these Git blob identities:

- README `d96aba4903661bee0bb359f52d8e390ab68ce037`
- leads `57f17c39dbcdc20be76d5b1eb834c4cce59c713b`
- tested ledger `bed51bc6aea77023acc20c116dd414d23cb8d988`
- reading-order pool `6f521631f0c53a72374097d6c21667e722475924`
- video-channel data `457cb0614331dca68450697220a38ed2372fdda6`

Issue 18 added 109 on-screen and 110 spoken BIP39-list entries absent from the
old written pool. Five words have direct portfolio-table context: `atom`,
`link`, `basic`, `token`, and `dash`. The transcript also contains literal
`possible` and `win`.

Consequences:

- Do not run `hook-finish`: upstream R1/R1b already included `finish`, although
  their exact manifests are unavailable for locally certified subtraction.
- Do not run `hook-win` as built: its substring provenance and forced
  `winter`+`win` coupling are superseded by literal spoken evidence.
- Hold `hook-possible`: its local multiset delta is exact, but it belongs in
  the unified literal video-channel ranking rather than a substring lane.
- Do not duplicate the issue-18 contributor's announced reading-order coin
  extension. The three manifests built here use free order and are conceptually
  distinct.

The upstream 2026-09-09 oracle change to derive invalid-checksum phrases does
not alter this production contract. It was motivated by another puzzle. This
challenge explicitly targets a MetaMask recovery phrase, so the primary lane
remains BIP39-checksum-valid. Removing the gate would increase expensive
PBKDF2/address derivations by approximately 16 and requires a separately
approved sensitivity.

The resulting three disjoint production branches and their cost projections
are recorded in `runpod/PRODUCTION_REVIEW.md`. External claims are inputs to
ranking, not locally certified negative results.

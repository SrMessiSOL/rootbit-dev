# Remaining work toward the full Percolator research port

Baseline spec: Percolator v16.9.1 at the pinned commit. This is an independent
offline research port, not an official release, and not ready for real funds.

| Layer | Evidence / status |
|---|---|
| Narrow and full-width unsigned arithmetic | Compiled Rootbit ELFs; deterministic integer-oracle replay |
| Checked signed full-width arithmetic | Compiled Rootbit ELFs; independent mathematical replay |
| Persistent-width exact mul/div | Specialized compiled ELFs; same-input comparisons |
| Pure notional, effective quantity, margin, single funding-segment math | Compiled, synthetic valuation replay |
| Selected mathematical lemmas | 25 actual Z3 checks, not compiler equivalence |
| Exact upstream Rust outputs | Expanded harness and branch-only CI prepared; no Rust or remote CI execution observed |
| Portable research state | Six versioned record layouts; compiled and independently replayed |
| Portable representation of full market and portfolio | Partial synthetic projection only; production layout not implemented |
| State transition engine | Five arithmetic-only state projections and host-composition test; complete position lifecycle, credit, reconciliation and transition engine not implemented |
| Complete upstream public routes and invariant suite | Not implemented |
| Solana wrapper, authentic account loading, custody, runtime limits | Not implemented |
| Actual LiteSVM execution and compute units | 25,489 standalone cases, 72 paired calls, 264 chained composition calls, 64 additional K-projection chain calls; signature verification disabled; all successful |
| Actual validator execution | Not measured |
| Full reproducible Rust-vs-Rootbit risk engine benchmark | Not measured |
| Production safety certification, review, mainnet deployment | Not performed; research only |

The next technical gate is to run the pinned Rust oracle in a Rust-enabled
isolated environment. LiteSVM now runs in the current environment using the
pinned Rootbit Playground WASM. Extend the bounded research state representation
and translate state transitions in small units
and require exact reference output and unchanged-state rejection tests
before treating any operation as equivalent. Rootbit's pinned loop-free
source, bounded stack and fixed layout mean a whole-library transliteration
is not simply a source file conversion; native bounded types, control flow,
and shared helpers may be needed. No claim of full-engine parity is made.

The experimental branch `research/percolator-rootbit` of
`SrMessiSOL/rootbit-dev` contains the research source and reproducible
receipts at `research/percolator-rootbit/`; the default branch is untouched.
No merge, PR, deployment or actual fund movement is part of this checkpoint.
The branch-specific workflow is present but no remote run has been observed.

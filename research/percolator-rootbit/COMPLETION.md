# Remaining work toward the full Percolator research port

Baseline spec: Percolator v16.9.1 at the pinned commit. This is an independent
offline research port, not an official release, and not ready for real funds.

| Layer | Evidence / status |
|---|---|
| Narrow and full-width unsigned arithmetic | Compiled Rootbit ELFs; deterministic integer-oracle replay |
| Checked signed full-width arithmetic | Compiled Rootbit ELFs; independent mathematical replay |
| Persistent-width exact mul/div | Specialized compiled ELFs; same-input comparisons |
| Pure notional, effective quantity, margin, single funding-segment math | Compiled, synthetic valuation replay |
| Selected mathematical lemmas | 42 actual Z3 checks, not compiler equivalence |
| Exact upstream Rust outputs | Expanded harness and branch-only CI prepared; no Rust or remote CI execution observed |
| Portable research state | Eleven versioned research layouts, compiled and independently replayed |
| Portable representation of full market and portfolio | Partial synthetic projection only; production layout not implemented |
| State transition engine | Partial integrated F/K/B refresh and four-leg aggregation, synthetic four-domain reservation state and observation lifecycle. Actual position lifecycle, value movement, authorization, and production reconciliation remain pending. |
| Source-domain credit and quote-stock arithmetic | Three pure compiled kernels and synthetic reservation relabeling; no authentic backing, individual lien lifecycle or value movement |
| Complete upstream public routes and invariant suite | Not implemented |
| Solana wrapper, authentic account loading, custody, runtime limits | Not implemented |
| Actual LiteSVM execution and compute units | 26,770 standalone cases, 72 paired calls, 264 chained composition calls, 64 additional K-projection chain calls, 120 credit/stock dataflow calls, 304 integrated-engine and 240 reservation dataflow calls, 108 observation lifecycle calls; signature verification disabled; all successful |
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


## Definition of done for the independent repository

Milestone 8 implements a bounded mathematical refresh and aggregation path
with fixed leg identities/snapshots plus a separate simulated reservation
state. A genuine opening/resizing/closing lifecycle and integrated
reconciliation against authenticated market/account records remain open.
See [ENGINE_INTEGRATION.md](ENGINE_INTEGRATION.md). Milestone 9 adds
synthetic position observation lifecycle and inactive legs, not
production settlement/trading semantics: [POSITION_LIFECYCLE.md](POSITION_LIFECYCLE.md).

The name **percolator-rootbit** is reserved for the eventual separate
repository. Do not represent this checkpoint as a finished port. The
following are mandatory gates, not a percentage based on kernel count:

- [ ] Pinned original Rust oracle executed and compared, including all
  relevant state-machine reference behavior (not just scalar math).
- [ ] Complete bounded state representation and supported transition
  lifecycle, with source-domain and instance isolation.
- [ ] Actual authenticated state, conservation, reservation and account
  validation; no caller-supplied proof facts or authority in lieu of checks.
- [ ] Upstream invariant coverage and reproducible independent tests,
  with expected rejection state and runtime behavior checked.
- [ ] Reproducible compiler build, complete Rust-vs-Rootbit comparative
  evidence, and independent technical review.
- [ ] User-approved release into a distinct repository after the preceding
  criteria; any eventual Solana deployment is a separate decision.

Current receipts substantiate mathematical and local LiteSVM progress only.

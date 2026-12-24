# Milestone 9 — synthetic position observation lifecycle

The integrated leg and portfolio kernels now interoperate with a dedicated
versioned control record and a bounded observation lifecycle:
`state_synthetic_position_lifecycle` (15,712-byte ELF). This is **not**
the production Percolator trade/position lifecycle. No order, collateral
movement, PnL realization, leverage approval, withdrawal or token flow
is performed. Its semantics are explicitly synthetic.

An inactive leg is represented by zero basis, zero research weight, zero
risk exposure, and zero B remainder. Historical F/K/B cumulative fields
are preserved rather than treated as money. The control record carries
a synthetic instance/asset/side and a revision separate from the market
snapshot epoch. Each accepted lifecycle mutation changes the control
revision. The existing active-leg refresh remains a separate instruction.

| Synthetic observation | Preconditions and effect |
|---|---|
| Attach | Inactive record, same instance/asset/side label, nondecreasing snapshot epoch; initialize basis at the supplied current A and copy index snapshots, preserving historical totals. |
| Resize | Active record refreshed at the supplied epoch, exact F/K/B snapshot boundary and zero B carry; rebase synthetic quantity at the supplied current A, preserve totals. |
| Detach | Same exact-boundary requirements, zero synthetic exposure afterward, preserve historic totals. |
| Idle observe | Inactive record and advancing epoch; synchronize index snapshots and keep exposure zero, preserve historical totals. |

For this research-only lifecycle the synthetic weight equals basis.
The input is a new synthetic basis magnitude, not a public effective
trade-size delta. This is not an implementation of the upstream A-index
resize, settlement, social weight, claim, collateral or authority rules.
The supplied market snapshot is not authenticated and its labels are
not actual account identities. A production implementation needs genuine
settlement and provenance before position changes.

`state_integrated_portfolio4` now also accepts an inactive leg with
zero risk exposure, weight and remainder. It otherwise requires four
canonical asset slots synchronized at a common epoch and aggregates
historic math totals even for inactive legs. Histories perform lifecycle
changes before the portfolio observation of that epoch. A same-epoch
lifecycle update after aggregation has no production freshness or
health-certificate mechanism in this research model.

## Evidence

- `results-lifecycle.json`: 145 standalone fixtures, 89 accepted and
  56 expected rejections; both writable output records checked.
- `results-engine.json`: updated 165 standalone integrated fixtures
  (88 leg refresh, 77 portfolio aggregation) with two additional
  inactive portfolio fixtures.
- `results-lifecycle-runtime.json`: six actual LiteSVM three-epoch
  histories, **108 calls**, involving attach, active refresh, resize,
  detach, idle observations, reattach and portfolio aggregation.
  The histories feed both returned writable records into the next
  call. Each lifecycle step preserves the historical accumulators.
  Six expected stale revision rejections match exact custom errors;
  the runtime API does not expose rollback bytes.
- Full actual LiteSVM regression: **45 distinct hash-reproducible ELFs,
  26,770/26,770 standalone fixtures**. The original Rust engine remains
  unexecuted; these are independent arithmetic checks.

## Reproduction

```sh
python3 tools/gen_engine.py --check
python3 tools/gen_lifecycle.py --check
python3 tests/replay_engine.py --compiler /path/to/rootbit-dev
python3 tests/replay_lifecycle.py --compiler /path/to/rootbit-dev
python3 tools/build_all.py --compiler /path/to/rootbit-dev --output /tmp/percolator-elfs
python3 tests/replay_engine_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
python3 tests/replay_lifecycle_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
```

The independent repository release gate in [COMPLETION.md](COMPLETION.md)
continues to require full upstream-equivalent state, authorization,
accounting and reference execution.

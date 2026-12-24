# Milestone 8 — integrated synthetic state transitions

Reference: Percolator v16.9.1, pinned upstream
`afdadecaf807ff6f39a7f752e35d0cc5b2042ae1`, and the Rootbit compiler
`4238011c7e32a4922df309674d36c92acb06b314` (3.7.0).
This records the milestone-8 baseline; milestone 9 supersedes portfolio
aggregation to include inactive legs (see [POSITION_LIFECYCLE.md](POSITION_LIFECYCLE.md)).
This is an independent mathematical research implementation, not the
production Percolator account ABI or a live financial protocol.

## Integrated records and instructions

| Kernel | What runs in one Rootbit invocation | ELF bytes |
|---|---|---:|
| `state_integrated_leg_refresh` | Exact F carry, mathematical K projection, B quotient/remainder carry, effective quantity, conservative notional, maintenance and initial requirements. The supplied immutable snapshot and mutable leg must match their synthetic instance, asset and side; revision must advance. | 167,024 |
| `state_integrated_portfolio4` | Aggregates four distinct indexed legs of one synthetic instance at a common revision. Risk totals are checked U128; signed F/K and unsigned B sums are widened to 192 bits. | 34,984 |
| `state_reservation_book4` | Canonical four-domain raw-atom reserve/encumbrance state. Valid and impaired quantities remain within each reservation and global reserve totals remain within immutable insurance stock. Allocation, free release, encumber, unencumber, impairment, and impaired release are synthetic relabeling only. | 10,656 |

`tools/engine_layouts.py` declares the versioned little-endian U64 records.
Sizes and field offsets are independently checked against the compiled
Rootbit account layouts. The integrated leg reuses the established
mathematical generators, with scoped locals to fit the pinned compiler.
It commits its revision only after all three index updates and valuation.
The Python simulator checks exact post-state or unchanged modeled state
when rejection is expected. The actual LiteSVM transaction runner checks
returned writable bytes and custom errors but does not expose rejected
transaction post-state.

The synthetic revision/identity labels are **not** authentication. The
immutable snapshot is a test fixture, not an authenticated price, time or
market source. Position basis, side and weight are fixed for these refresh
tests (four active legs); opening, resizing, clearing, real K settlement,
actual source claims, negative-PnL backing, fees, settlement, margin
approval, order execution and recovery are not implemented by these
instructions. The reserve book has fixed budgets and stock, no individual
lien ownership or value-consuming transition. It cannot authorize
withdrawals or any production operation. The aggregation assumes
previously validated leg outputs, not caller-supplied risk attestations
that could authorize actual actions.

## Evidence

- `results-engine.json`: 163 standalone fixtures covering the integrated
  leg and portfolio kernels, 130 accepted and 33 expected rejections.
- `results-reservation.json`: 214 standalone fixtures, 144 accepted and
  70 expected rejections.
- `results-engine-runtime.json`: eight four-leg, five-epoch histories,
  **304 actual LiteSVM calls**. Includes 160 integrated leg calls, 40
  accepted integrated portfolio calls, eight expected epoch rejection
  calls, and 96 individual kernel calls. Thirty-two integrated leg
  transitions were directly compared against actual separate F/K/B
  executions for the same mathematical inputs. All successful output
  bytes are consumed by the next call and match the independent oracle.
- `results-reservation-runtime.json`: eight further histories,
  **240 actual LiteSVM calls**. Includes 192 accepted reservation
  transitions, eight expected rejection calls, 32 source-credit
  mathematical projections sourced from actual reserve output, and eight
  static stock reconciliations. Global stock stays immutable. There is
  no real custody or claim lifecycle.
- `results-reservation-proof.json`: nine actual Z3 mathematical lemmas
  (all assumptions satisfiable, negated conclusions unsatisfiable).
  Together with milestone 7, 42 mathematical lemmas, not formal compiler
  or full-protocol equivalence.

The milestone-8 regression was **44 hash-reproducible ELFs and 26,623/26,623
standalone LiteSVM calls** (23,593 accepted byte matches and 3,030 exact
expected rejections). The integrated leg's 65 accepted standalone
fixtures measured 19,418–20,461 local runtime CU (mean 19,973.477);
the portfolio aggregation measured 3,879 CU on its 65 accepted fixtures.
These are pinned local LiteSVM measurements, not signed validator
transactions or Rust-vs-Rootbit engine benchmarks.

## Reproduce

```sh
python3 tools/gen_engine.py --check
python3 tools/gen_reservation.py --check
python3 tests/replay_engine.py --compiler /path/to/rootbit-dev
python3 tests/replay_reservation.py --compiler /path/to/rootbit-dev
python3 proofs/check_reservation.py
python3 tools/build_all.py --compiler /path/to/rootbit-dev --output /tmp/percolator-elfs
python3 tests/replay_engine_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
python3 tests/replay_reservation_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
```

See [COMPLETION.md](COMPLETION.md) for release gates. The pinned original
Rust reference and GitHub Actions remain unexecuted in this environment.

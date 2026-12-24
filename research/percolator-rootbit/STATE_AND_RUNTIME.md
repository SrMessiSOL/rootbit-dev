# Milestones 5–6 — stateful research projections and actual LiteSVM replay

Percolator v16.9.1 remains the pinned mathematical reference. Research-only,
offline, no real account/custody ABI, no transaction submission, no funds.

## Added state records

All version-1 records are arrays of little-endian U64 fields. The
`tools/state_layouts.py` codec is independently tested against the compiled
Rootbit account layouts (relative to account data start), including exact
record size and field offsets. Actual production Percolator layouts are
different and are not implemented.

| Record and program | What the synthetic update calculates |
|---|---|
| 72-byte asset funding record; state_funding_accrual | Updates both side F indexes together from a supplied signed rate, elapsed slots, price and side A. Exact signed floor, both persistent I128 results checked, MIN rejected. Updates supplied slot/price after arithmetic success. |
| 72-byte loss-carry record; state_loss_carry | From supplied U128 weight, target index, previous B-like snapshot and remainder, computes exact U256 numerator, quotient and remainder at scale 10^21. Carries the remainder and updates a checked U128 synthetic cumulative quotient. |
| 56-byte funding-leg record; state_funding_leg_carry | Pays no actual value; computes mathematical signed funding delta and advances F snapshot by the specified exact signed ceiling rule. Checks persistent I128 cumulative amount and snapshot, and residual direction. |
| 56-byte K-leg record; state_k_leg_projection | Evaluates the exact signed K-pair floor, updating a checked synthetic cumulative I128 and setting the research snapshot to target. No production K reconciliation, price accrual or transfer. |
| 184-byte market valuation input and 232-byte portfolio record; state_portfolio_revalue4 | Derives four effective quantities from supplied absolute basis and side A, computes conservative notionals and two-stage margins, and records observation sequence and gross valuation. No health certificate, eligibility, or authorization. |

The loss-carry record is not the production social-loss or insurance ledger.
The funding accrual accepts a **supplied** segment; it does not authenticate
time, price, rate or config and does not perform claim-bound refresh. The
portfolio records contain supplied negative-loss magnitudes and no positive
credit, backing, claims, liens, or obligations. The observation sequence is
informational, not a claim of freshness. None of these programs authorizes a
trade, withdrawal, liquidation, transfer or market close.

## Evidence: state replay on Rootbit's offline simulator

- `results-state.json`: 638 standalone cases and 36 ten-call state sequences
  (360 calls), including 36 expected sequence rejections.
- `results-funding-leg.json`: 176 standalone cases and eight six-call
  state sequences (48 calls), including eight expected sequence rejections.
  Four exact-divisibility histories equal a direct settlement at the final
  target.
- `results-k-leg.json`: 176 standalone cases and eight six-call sequences
  (48 calls), including eight expected sequence rejections. Four histories
  whose payments are each exactly integral match direct settlement.
- `results-k-runtime.json`: eight additional eight-call accepted histories
  (64 actual LiteSVM invocations), feeding writable output bytes into each
  next invocation and verifying final SHA256 and per-step output.
- `results-state-proof.json`: nine additional SMT mathematical lemmas checked
  with Z3 4.13.3.0; assumptions satisfiable, negated conclusions unsatisfiable.
  Combined with milestone 4, 25 mathematical lemmas. Not a formal verification
  of IR, sBPF, runtime rollback or the complete protocol.
- `results-composed-state.json`: three multi-asset, two-portfolio scenarios,
  four ticks each, 264 ELF executions. All state hashes equal the independent
  big-integer reference. The test host supplies synthetic market segments and
  loss-index increments, wires actual outputs into the next call, and forms
  loss operands from the two synthetic accumulators. This is host composition,
  not one SVM instruction and not an implementation of token flow.

## Actual LiteSVM 0.18.1

The pinned Rootbit compiler repository already contains the compiled
Playground LiteSVM WebAssembly. Both JS and WASM artifacts were fetched from
the exact compiler commit and verified against the repository's SHA256SUMS
and Git blob hashes:

| File in rootbit-dev | Git blob SHA1 | SHA256 |
|---|---|---|
| docs/litesvm.js | dbeea3a1810b06f0eb415cc8fcbc6191933f6dc8 | f89c11b0c1f4513a5ecc2758683e77e2bb1c45e6c4a3a2955f9d47f383a86211 |
| docs/litesvm_bg.wasm | 700c3e65e6b47af4d58683995da76e7ba5be3f19 | b3a9c3a8c4afa499d354e66941b73e50e96960ecfea9bbcc204cc688d9b76e78 |

This uses real LiteSVM transaction simulation in the compiled WASM, **not**
the Rootbit Python instruction simulator. It creates a fresh local VM,
signer flags and synthetic account data per call, with signature verification
disabled. No real keys, RPC or external network calls. The pinned Playground
`measure` API returns CU and writable account post-bytes on success; on
failure it returns the transaction error, not rollback account bytes.

`results-litesvm.json` records all 26,770 standalone replay invocations across
45 distinct generated programs: 23,684 accepted calculations match the
expected writable bytes and 3,086 expected custom errors match exactly.
Runtime rejection post-state is not exposed by the Playground API; error
codes were checked, not runtime rollback account bytes. The independent
Python simulator's rollback model was also tested, separately.

`results-litesvm-paired.json` measures the same twelve accepted numeric
inputs in each compact/full-width pair (72 runtime calls total):

| Math contract | 128-bit ELF | 256-bit ELF | 128-bit mean runtime CU | 256-bit mean runtime CU |
|---|---:|---:|---:|---:|
| Floor + remainder | 39,016 | 129,720 | 2,590.583 | 7,672.333 |
| Ceiling | 39,624 | 130,880 | 2,629.667 | 7,753.000 |
| Signed floor | 41,280 | 133,944 | 2,669.083 | 7,825.167 |

Measured on one local LiteSVM simulation per accepted input; no signatures,
CPI, RPC, validator, fee or whole-program Rust benchmark. Ratios reflect
specialization to 128-bit operands, not a claim that all arithmetic inputs
or different implementations can be compared directly.

`results-composed-litesvm.json`: all three composed scenarios and 264 calls
also executed in LiteSVM. The actual returned writable bytes were decoded
and used in the next call. All final state hashes matched the reference and
local simulator replay. No single-transaction atomicity or real protocol
state machine claim.

## Milestone 7 credit and stock arithmetic

Three further pure kernels and 120 composed actual LiteSVM calls are
covered in [CREDIT_AND_STOCK.md](CREDIT_AND_STOCK.md). The complete
standalone replay now includes their 757 cases.

## Milestone 8 integrated state and reservations

Atomic mathematical leg refresh and synchronized four-leg aggregation plus
a separate canonical synthetic reserve record are described in
[ENGINE_INTEGRATION.md](ENGINE_INTEGRATION.md). The complete standalone
replay adds 377 cases; another 544 runtime calls cover chained histories.

## Milestone 9 observation lifecycle

A synthetic position observation lifecycle and inactive portfolio slots add
147 standalone cases and 108 runtime calls. See
[POSITION_LIFECYCLE.md](POSITION_LIFECYCLE.md).

## Reproduction from a trusted pinned Rootbit checkout

The external WASM is not copied into this project. Use the two files under
`docs/` of Rootbit commit 4238011c7e32a4922df309674d36c92acb06b314.
The runners reject a mismatched JS, WASM or ELF hash. Node.js 24 was used.

```sh
python3 tools/gen_state.py --check
python3 tools/gen_credit.py --check
python3 tools/gen_engine.py --check
python3 tools/gen_reservation.py --check
python3 tools/gen_lifecycle.py --check
python3 tests/replay_state.py --compiler /path/to/rootbit-dev --samples 160 --sequence-samples 12
python3 tests/replay_funding_leg.py --compiler /path/to/rootbit-dev --samples 100 --sequence-samples 8
python3 tests/replay_k_leg.py --compiler /path/to/rootbit-dev --samples 100 --sequence-samples 8
python3 proofs/check_state.py
python3 tests/replay_credit.py --compiler /path/to/rootbit-dev
python3 proofs/check_credit.py
python3 tests/replay_engine.py --compiler /path/to/rootbit-dev
python3 tests/replay_reservation.py --compiler /path/to/rootbit-dev
python3 proofs/check_reservation.py
python3 tests/replay_lifecycle.py --compiler /path/to/rootbit-dev
python3 tests/replay_composed.py --compiler /path/to/rootbit-dev --scenarios 3 --ticks 4
python3 tools/build_all.py --compiler /path/to/rootbit-dev --output /tmp/percolator-elfs
python3 tests/export_litesvm.py --compiler /path/to/rootbit-dev --elfs /tmp/percolator-elfs --output /tmp/percolator-all.jsonl
node tests/run_litesvm.cjs /path/to/rootbit-dev/docs /tmp/percolator-elfs /tmp/percolator-elfs/manifest.json /tmp/percolator-all.jsonl
python3 tests/export_litesvm.py --compiler /path/to/rootbit-dev --elfs /tmp/percolator-elfs --output /tmp/percolator-paired.jsonl --paired
node tests/run_litesvm.cjs /path/to/rootbit-dev/docs /tmp/percolator-elfs /tmp/percolator-elfs/manifest.json /tmp/percolator-paired.jsonl
python3 tests/replay_composed.py --compiler /path/to/rootbit-dev --scenarios 3 --ticks 4 --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
python3 tests/replay_k_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
python3 tests/replay_credit_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
```

The exact original Rust oracle is not run here: no Rust compiler is installed.
No production Percolator state or protocol transitions have been verified
against the upstream implementation. Full-engine parity is still open.

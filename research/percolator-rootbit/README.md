# Percolator on Rootbit

Independent educational research port of the arithmetic underlying
[Percolator](https://github.com/aeyakovenko/percolator).
Not a perpetual exchange, not a drop-in replacement for the engine, not audited.
No deployment, wallets, funds, RPC endpoints, or transaction submission.

## Pinned references

- Percolator v16.9.1 spec, [afdadecaf807ff6f39a7f752e35d0cc5b2042ae1](https://github.com/aeyakovenko/percolator/tree/afdadecaf807ff6f39a7f752e35d0cc5b2042ae1)
- Rootbit v3.7.0, [4238011c7e32a4922df309674d36c92acb06b314](https://github.com/SrMessiSOL/rootbit-dev/tree/4238011c7e32a4922df309674d36c92acb06b314)
- Exact compiler blob hashes: `compiler-blobs.json`.
- Exact upstream Rust oracle blob hash: `tests/replay_upstream.py`.

This port implements standalone mathematical contracts in Rootbit with a
synthetic signer-owned result account. It does **not** implement the production
Percolator account layout, entire Rust function domains, error ABI, or
financial transition logic.

## Milestone 0: narrow arithmetic baseline

| Rootbit source | Scope | Corresponding contract |
|---|---|---|
| mul_div_floor.root | u64 × u64 / nonzero u64 → u128 | exact floor |
| mul_div_ceil.root | same input domain → u128 | exact ceiling |
| mul_div_floor_rem.root | same input domain → (u128, u64) | floor + remainder |
| widening_mul.root | full u128 × u128 → four u64 limbs | exact u256 product |

For division, zero denominator returns research status 100. The Rust helpers
have different failure behavior; the ports claim numeric equivalence only on
the specified nonzero-denominator domain.

Milestone 0: 4,360/4,360 cases passed (4,000 accepted, 360 expected zero
denominator rejections).

## Milestone 1: complete checked unsigned wide arithmetic

The project now includes full U256 add/subtract/compare, exact U256×U256→U512,
U512/U256 checked division with arbitrary nonzero divisor, and fused
U256×U256/U256 floor/remainder and ceiling, with exact 512-bit intermediate
products. It includes smaller stepping kernels and single-word division as
additional building blocks.

The full division, multiply-divide floor/remainder and ceiling programs each
compile to a single standalone Rootbit ELF. The checked U256 result rejects
quotient overflow (and ceiling-only overflow).

Replayed 6,301 additional wide-kernel cases and 1,067 full-division /
multiply-divide cases. All passed. Together with the reproduced baseline:
**11,728/11,728 standalone kernel cases** (plus eight separately reported
host-composed long-division scenarios). These are simulation cases, not
formal proofs. The optimized 128-bit widening product reduced ELF bytes
from 19,648 to 5,256 (73.25%) and mean simulator steps from 11,471.429
to 546.167 over the same 406 test inputs (95.24%).

See [ARITHMETIC.md](ARITHMETIC.md) for contracts, source-level arithmetic
argument, status codes, performance qualifications and evidence.

## Milestones 2–4: checked signed math, pure valuation and specialization

- Seven signed I256 kernels: checked add/subtract/negate, compare, unsigned
  absolute magnitude, conservative floor division and exact signed mul-div.
- Six scalar or bounded portfolio arithmetic kernels: trade/risk notional,
  effective quantity, conservative margin arithmetic, one funding-index
  increment, fixed four-leg valuation without action authorization.
- Three compact U128/I128 exact-product division kernels for persistent-width
  calculations; they use an exact U256 intermediate rather than a U512 one.
  Across 12 identical accepted inputs per pair, the signed kernel compiled to
  41,280 bytes instead of 133,944 and ran a mean of 2,669.083 local steps
  instead of 7,825.167 (about 2.93x fewer steps). This is an internal
  specialization comparison, not a Rust-vs-Rootbit or actual CU benchmark.
- 16 mathematical lemmas checked using system Z3 4.13.3.0. They are not
  compiler, ELF, or complete engine proofs.

### Verified local evidence through milestone 4

| Replay | Standalone cases | Accepted |
|---|---:|---:|
| Narrow | 4,360 | 4,000 |
| Wide | 6,301 | 5,367 |
| Full unsigned | 1,067 | 951 |
| Signed | 9,917 | 9,288 |
| Valuation | 2,054 | 1,561 |
| Compact 128-bit | 800 | 629 |
| **Total** | **24,499** | **21,796** |

All standalone cases passed, including expected errors. These counts are test
invocations (some operations occur in more than one suite), not a claim of
24,499 unique inputs. Separately: eight host-composed long-division scenarios,
36 paired compact/wide comparisons, and 16 machine-checked math lemmas.
All **33 distinct** compiled ELF hashes were independently reproduced using
the pinned compiler source manifest. See [SIGNED_AND_RISK.md](SIGNED_AND_RISK.md)
and [COMPLETION.md](COMPLETION.md) for explicit scope and outstanding work.

## Milestone 5 — state projections and real runtime simulation

Four additional stateful research kernels and versioned records: joint
funding-index accrual, loss quotient/remainder carry, per-leg funding snapshot
carry, and four-leg portfolio revaluation. All use explicitly supplied
synthetic state; they do not implement the production Percolator ABI or
authorize an operation.

**37 distinct ELFs**; **25,313/25,313 standalone cases** pass the pinned
Rootbit Python simulator and actual LiteSVM 0.18.1 transaction simulation
(22,490 accepted byte-for-byte, 2,823 expected custom rejections). The
LiteSVM Playground WASM was fetched from the exact Rootbit compiler pin and
verified with the published SHA256 hashes. 25 mathematical lemmas passed.
Three multi-asset, two-portfolio host-composed histories (264 calls) also
pass both simulators with identical state hashes. See
[STATE_AND_RUNTIME.md](STATE_AND_RUNTIME.md) for reproduction, CU measurements
and scope. LiteSVM simulations are local and unsigned; no mainnet or validator.
The external WASM is a separate pinned dependency, not deployed code.

## Milestone 6 — isolated experimental branch and K projection

The project is now in the `research/percolator-rootbit` branch of
`SrMessiSOL/rootbit-dev`, with source under `research/percolator-rootbit/`.
No main/default branch changes or merge. The dedicated CI workflow is
branch-scoped; its remote execution is not yet observed.

A fifth arithmetic-only state kernel, `state_k_leg_projection`, evaluates
the signed K-pair floor with full-width intermediate arithmetic in a
56-byte synthetic record. Its snapshot reset is a research convention,
not production K reconciliation. **38 distinct ELFs** reproduce their
receipt hashes. All **25,489 standalone cases** pass actual pinned LiteSVM:
22,657 accepted writable-byte matches and 2,832 exact custom rejections.
Eight further K-only histories (64 accepted runtime calls) feed the actual
returned bytes into subsequent invocations; all match independent integer
arithmetic. No production state, funds, authorization or live network.

## Milestone 7 — realizable-credit and stock math

Three new offline kernels implement exact source-credit ratio, local
soft-credit floors, and static quote-stock reconciliation from supplied
synthetic terms. **41 distinct ELFs** reproduce their receipt hashes.
**26,246/26,246 standalone LiteSVM calls** passed: 23,319 accepted byte
matches and 2,927 exact custom rejections. Eight new Z3 lemmas bring the
mathematical total to 33. Twelve four-leg host dataflows additionally
exercise 120 runtime calls with no discrepancy. See
[CREDIT_AND_STOCK.md](CREDIT_AND_STOCK.md).

The eventual separate repository will be created only after the full
reference, state-machine and verification gates are satisfied. The current
branch is a research checkpoint, not a complete Percolator port.

## Milestone 8 — integrated state engine (research)

Three new state kernels integrate F/K/B refresh and valuation in one
instruction, four-leg portfolio aggregation at a common revision, and
bounded synthetic reserve/encumbrance relabeling. **44 distinct ELFs**,
**26,623/26,623 standalone LiteSVM calls** and 42 mathematical lemmas.
Eight integrated portfolio histories and eight reservation histories add
544 actual LiteSVM calls, including 32 direct comparisons of integrated
leg output against the three independent F/K/B programs.
See [ENGINE_INTEGRATION.md](ENGINE_INTEGRATION.md). This remains a partial
state-machine research port, not a production implementation.

## Milestone 9 — synthetic observation lifecycle

A dedicated versioned lifecycle kernel supports synthetic attach,
resize, detach and idle observation at validated revision/rounding
boundaries while preserving historical index accumulators. The
portfolio kernel now includes inactive legs. **45 distinct ELFs**,
**26,770/26,770 standalone LiteSVM calls** and 42 mathematical lemmas.
Six new actual runtime histories exercise 108 calls with two writable
records. See [POSITION_LIFECYCLE.md](POSITION_LIFECYCLE.md).
No production trade, clearing or collateral lifecycle is implemented.

## Reproduce (Python 3.10+)

With trusted, pinned Rootbit source available separately:

```sh
python3 tools/gen_limbs.py --check
python3 tools/gen_signed.py --check
python3 tools/gen_risk.py --check
python3 tools/gen_compact128.py --check
python3 tools/gen_state.py --check
python3 tools/gen_credit.py --check
python3 tools/gen_engine.py --check
python3 tools/gen_reservation.py --check
python3 tools/gen_lifecycle.py --check
python3 tests/replay.py --compiler /path/to/rootbit-dev
python3 tests/replay_wide.py --compiler /path/to/rootbit-dev --samples 150 --composition-samples 2
python3 tests/replay_full.py --compiler /path/to/rootbit-dev --samples 80 --digit-samples 500
python3 tests/replay_signed.py --compiler /path/to/rootbit-dev --samples 160
python3 tests/replay_risk.py --compiler /path/to/rootbit-dev --samples 180
python3 tests/replay_compact128.py --compiler /path/to/rootbit-dev --samples 160 --pair-samples 12
python3 proofs/check_arithmetic.py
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
```

The replay verifies the compiler source blobs, compiles each kernel once,
generates deterministic edge and random cases, and checks exact outputs against
Python arbitrary-precision integer arithmetic. It checks error status and
modeled rollback separately. The runner is Rootbit's offline instruction
simulator; its instruction counts are not validator CU. The proof runner needs
system libz3. The build script writes all ELFs and a manifest only after
each binary matches its recorded replay hash. The output directory must be new.
The milestone-5 archive also includes the prebuilt research ELFs and their
manifest under `artifacts/`; these are not a deployment package.

An optional true Rust reference harness is staged for a future Rust-enabled
environment. It compiles the hash-pinned upstream `wide_math.rs` and compares
numeric outputs of selected original unsigned Rust helpers against Rootbit:

```sh
python3 tests/replay_upstream.py --compiler /path/to/rootbit-dev \
  --percolator-wide-math /path/to/pinned/percolator/src/wide_math.rs
```

**Not run yet:** the upstream Rust oracle (no rustc in this environment),
actual validator execution, full engine proof, and formal compiler equivalence.
The branch-specific GitHub Actions workflow has not been observed running.
The expanded Rust oracle additionally checks selected signed and K-pair
helpers; these comparisons are prepared, not measured.

## Completion gate

The project does not yet implement a full Percolator engine. It is an
arithmetic, bounded valuation and partial synthetic-state foundation.
Actual LiteSVM replay is available, but independently compiled Rust reference
replay, the full production market/portfolio representation and all remaining
state transitions are necessary before a whole-engine performance claim. See
[COMPLETION.md](COMPLETION.md). No production release or real-funds deployment.

License: Apache-2.0; see LICENSE and NOTICE.

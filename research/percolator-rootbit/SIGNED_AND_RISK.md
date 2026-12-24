# Signed and valuation arithmetic milestones

Independent offline research; not a deployable risk engine.

Source: frozen Percolator v16.9.1 spec, commit
`afdadecaf807ff6f39a7f752e35d0cc5b2042ae1`, `spec.md` blob
`d0b6bd8782c0c2746b4e77cc4e55bd587dd5e7ed`. The generated sources
implement explicit mathematical contracts, not all Rust semantics or the
production market/portfolio layout. Compiler is pinned to Rootbit 3.7.0.

## Milestone 2 — signed I256

Signed inputs/outputs are little-endian four u64 limbs in two's complement.
MIN = -2^255 and MAX = 2^255-1. `i256_abs_u256` returns a U256
magnitude, including |MIN|. Comparison returns 0/1/2 for less/equal/greater.

| Kernel | Domain |
|---|---|
| i256_add / i256_sub | mathematical add/sub, checked signed range |
| i256_cmp | signed comparison |
| i256_abs_u256 | exact unsigned magnitude |
| i256_neg | checked negation |
| floor_div_signed_conservative | I256 divided by nonzero U256, mathematical floor |
| wide_signed_mul_div_floor | U256 times I256 divided by nonzero U256, floor, exact U512 magnitude product and checked signed result |

Status 110 means a value outside the specified signed output range. Zero
denominator status 100 is unchanged. No cast or wrap is accepted for an
unrepresentable signed result. These are intentionally strict mathematical
contracts, **not** proof of equivalence to all upstream Rust input domains.
No reference Rust outputs were checked in this environment.

Signed source-level argument: if a and b are represented by raw 256-bit words,
radix-wise addition/subtraction produces the modular result. Signed overflow
is checked separately through the input and result signs. For negation or
absolute magnitude, taking the radix complement plus one represents the
two's-complement operation, not an unbounded signed calculation. For
signed division, compute exact magnitude quotient q and remainder r with
0 <= r < d. Positive results use q; negative results use -(q + [r != 0]).
The latter represents floor because the residual is 0 when r = 0 and
d-r otherwise. Signed range is checked before writing any output.

`results-signed.json` records 9,917 successful synthetic executions, including
expected errors and simulator-modeled rollback.

## Milestone 3 — pure valuation

These kernels only calculate supplied quantities. They do not authenticate
accounts, select oracle prices, derive freshness, settle liabilities, create
credit, adjust a portfolio, authorize actions or certify health. Sign, absolute
quantity and penalty inputs must come from an independently validated engine;
that engine is out of scope here.

| Kernel | Contract / explicit research domain |
|---|---|
| trade_notional | floor(q * price / 10^6); unsigned absolute q <= 10^14, 0 < price <= 10^12 |
| risk_notional | ceil(q * price / 10^6) in same domain |
| effective_quantity | ceil(abs_basis * current_a / leg_a) for supplied non-reset basis; basis <= 10^14, both indices in [10^14, 10^15] |
| notional_margin | ceil risk notional, then ceil(notional * bps / 10,000) separately for supplied maintenance/initial rates; 0 <= mm <= im <= 10,000 |
| funding_index_delta | signed floor(rate_abs * dt * price * side_a / 10^9), sign given separately; rate_abs <= 10,000, dt is U64, positive price and bounded index as above |
| portfolio_valuation4 | fixed four-leg arithmetic projection; sums gross notional and per-leg requirements plus supplied lag penalty; returns supplied capital and summed negative-PnL magnitudes/fee debt/equity penalty separately |

The risk and trade notionals, non-reset quantity formula, and single-side
funding index arithmetic are mathematical projections of spec sections 1
and 8. The two-stage margin rounding and four-leg composition are an
explicit research model; no upstream health certificate is produced. The
funding kernel does not implement F-snapshot advancement or accrual cadence.
The effective quantity kernel returns an exact value in U128 even if it is
greater than the separate notional kernel's bounded input domain; a caller
must enforce that domain. No admission or approval decisions are returned.

The valuation outputs use pairs of u64 words for U128 except the funding
delta, which uses I256. Portfolio input is an exact fixed tuple of four
synthetic legs; each supplied loss, capital, fee debt, and penalty is U64
and the sums use U128. Every price (including a zero-quantity leg's supplied
price) must satisfy the positive-price domain.

Status 120: quantity outside bound. 121: price outside bound. 122: index
outside chosen domain. 123: invalid supplied bps. 124: absolute funding rate
outside bound. Status 103 covers invalid sign bit. These are research
errors, not upstream ABI.

`results-risk.json` records 2,054 successful synthetic executions, including
expected rejections and modeled rollback.

## Machine-checked source arithmetic lemmas

`proofs/check_arithmetic.py` runs actual Z3 via system libz3 and checks each
assumption conjunction is satisfiable, then its conjunction with the negated
property is unsatisfiable. The statements are manually formulated, not
extracted from the compiler. All 16 recorded lemmas passed with Z3 4.13.3.0.
They cover signed sign/overflow logic, abs/negation, digit carry/borrow,
radix product width, negative rounding remainder and widths, and selected
valuation bounds. The report includes statement hashes.

These are mathematical lemmas; they are **not** end-to-end formal proofs of
the Rootbit source, ELF, compiler, stateful risk transitions or SVM runtime.

## Milestone 4 — persistent-width specialization

`u128_mul_div_floor_rem`, `u128_mul_div_ceil` and
`u128_i128_mul_div_floor` use two u64 input limbs per operand and divisor.
They build the exact U256 product, normalize the U128 divisor and its product
together, then perform four radix-2^32 division rounds (instead of eight
for U256 output). Each round uses the same estimate/correction/range check
argument as ARITHMETIC.md, now with four radix digits. Outputs are U128
or I128 as designated, and checked range errors are 108/109/110. Signed
input/output includes I128 MIN where mathematically valid; production
persistent-value schemas have additional constraints not encoded here.
`results-compact128.json` records independent exact-integer replay and a
paired same-input local simulation comparison with the full-width kernels.

### Measured same-input comparison

| Compact kernel | Compact ELF | Full-width ELF | Compact mean local steps | Full-width mean local steps |
|---|---:|---:|---:|---:|
| floor + remainder | 39,016 | 129,720 | 2,590.583 | 7,672.333 |
| ceiling | 39,624 | 130,880 | 2,629.667 | 7,753.000 |
| signed floor | 41,280 | 133,944 | 2,669.083 | 7,825.167 |

Each pair has 12 identical accepted mathematical inputs. 800 standalone
compact replay cases passed, plus 36 paired comparisons (the latter are
counted separately). No claim is made about Rust performance, real compute
units, deployment costs, or the whole Percolator engine.

# Milestone 7 — source-credit and quote-stock projections

Reference: Percolator v16.9.1, pinned
`afdadecaf807ff6f39a7f752e35d0cc5b2042ae1`, sections 2, 2.4, 5.1.1 and 6.
This is an independent arithmetic research implementation. All quantities,
stock classes, claim aggregates and factors are supplied synthetic data;
they are not authenticated Percolator accounts, fresh backing proofs or
approval inputs. No token transfer, lien lifecycle or trade is implemented.

## Contracts

| Generated kernel | Mathematical contract | ELF bytes | Standalone cases |
|---|---|---:|---:|
| `source_credit_rate_math` | Checked available backing, saturating unliened claim bound, exact floor of the scaled credit ratio | 45,760 | 243 |
| `soft_credit_math` | Minimum of eight bounded local factors, then two conservative floors for local value and soft credit | 40,000 | 322 |
| `quote_stock_reconcile_math` | Checked static reconciliation of the twelve persistent quote-stock classes against a supplied vault, deriving the junior residual | 14,944 | 192 |

U128 input amounts use two little-endian U64 words. The credit ratio forms
an exact widened radix-2^32 product (padded to U256); it does not form a
potentially overflowing U128 multiplication. Soft-credit scaled products
likewise use widened digits and exact integer division. Static stock
reconciliation uses sequential checked subtraction; a class total larger
than the vault is rejected without producing a result.

The source credit kernel validates arithmetic consistency only. The
`zero_claim_proven` field is a fixture representing a previously established
claim-absence fact, not an implementation of that proof. Likewise the
local factors and separately supplied rate are arithmetic operands, not
engine-authoritative values. The stock projection assumes no live transit
classes; reservation counters are not quote-stock classes. A production
implementation must enforce all of those premises independently and
atomically, including canonical source-domain and stock ledgers.

## Reproducible evidence

- `results-credit.json`: 757 standalone calls against independent Python
  integers (662 accepted, 95 expected rejections).
- `results-credit-proof.json`: eight mathematical lemmas, actual Z3
  4.13.3.0 checks. All assumptions satisfiable and negated conclusions
  unsatisfiable. Not an IR/ELF equivalence or protocol proof.
- `results-litesvm.json`: 26,246 standalone calls across all 41 compiled
  programs; all passed actual pinned LiteSVM. For accepted fixtures the
  writable bytes match exactly. Error codes match for expected rejections;
  the Playground API does not expose runtime rejection post-state.
- `results-credit-runtime.json`: twelve four-leg synthetic histories,
  120 actual runtime calls (48 source credit, 48 soft credit, 12 stock
  reconciliation, 12 portfolio valuation). Actual rate bytes feed the
  subsequent soft-credit call. Each source is distinct and explicitly
  supplied to the host; the host also records informational equity operands
  and hashes of actual output bytes. This is not an on-chain atomic health
  certificate or a test of real authenticated source state.

All results use Rootbit 3.7.0 at pinned compiler commit
`4238011c7e32a4922df309674d36c92acb06b314`.
The pinned original Rust oracle remains unexecuted: a Rust-enabled runner
and real upstream differential tests are still required.

## Reproduction

From the project root with the trusted pinned Rootbit compiler available:

```sh
python3 tools/gen_credit.py --check
python3 tests/replay_credit.py --compiler /path/to/rootbit-dev
python3 proofs/check_credit.py
python3 tools/build_all.py --compiler /path/to/rootbit-dev --output /tmp/percolator-elfs
python3 tests/replay_credit_runtime.py --compiler /path/to/rootbit-dev --svm-dir /path/to/rootbit-dev/docs --elfs /tmp/percolator-elfs
```

See [STATE_AND_RUNTIME.md](STATE_AND_RUNTIME.md) for standalone runtime
fixture generation and complete replay. See [COMPLETION.md](COMPLETION.md)
for the release gate and outstanding work.

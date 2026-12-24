# Rootbit Port CLI (research v0.3.0)

Conservative source-to-source migration from a checked Rust **value-function subset** to Rootbit. Percolator is the first real case, pinned to upstream commit `afdadecaf807ff6f39a7f752e35d0cc5b2042ae1`. The translator uses syntax, types, and direct call graphs, not function-name templates. A separately visible, hash-bound adapter implements the wide math library's primitive operations. Unknown syntax and unproved bindings remain blocked.

## Quick start

This is an installable CLI, not a general Rust compiler. The implementation is intentionally fail-closed: it emits only supported value/state-function subsets and records blockers.

Python 3.10+, Node.js, the hash-pinned Rootbit 3.7.0 compiler and Playground LiteSVM JS/WASM are required. Rust (64-bit, overflow checks enabled) is additionally required for the direct upstream expectation gate. The pipeline uses no network or wallet. From this directory in the experimental Rootbit checkout:

```sh
./rootbit-port --help
./rootbit-port port fixtures/generic/scalars.rs --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-scalars --samples 40 --require-complete
./rootbit-port port fixtures/generic/composed.rs --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-composed --samples 60
./rootbit-port port fixtures/generic/modules --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-modules
./rootbit-port port fixtures/generic/state.rs --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-state --samples 150

# Supply a local checkout of the pinned upstream commit. This intentionally
# permits an explicitly reported partial translation, but requires Rust.
./rootbit-port port /path/to/percolator/src --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-percolator --percolator \
  --runtime-only --require-rust
./rootbit-port benchmark /tmp/rootbit-port-percolator/verify
```

Use the wrapper directly, `python3 -m portcli`, or install locally using `python3 -m pip install --no-build-isolation --no-deps .` (requires setuptools >=68). Fresh output directories only. Upstream source is not vendored: exact Git blob pins are in `portcli/percolator-source-pins.json`. Compiler, JS and WASM must match pinned bytes.

## Commands

| Command | Purpose |
| --- | --- |
| `scan SOURCE` | Inventory and supported lowering; reports unsupported functions and source hashes. |
| `translate SOURCE --out DIR` | Generate standalone Rootbit programs and provenance manifest. |
| `build PORT --compiler ROOT --out DIR` | Compile individual programs into sBPF ELF. |
| `verify SOURCE --port PORT --elfs ELFS --compiler ROOT --svm-dir DIR --out DIR --local` | Regenerate sources and ELF, compare typed reference and local execution. |
| `port SOURCE --compiler ROOT --svm-dir DIR --out DIR` | One command for all stages; both runtime paths by default. |
| `benchmark VERIFY_DIR` | Actual accepted-case LiteSVM CU and ELF sizes, **not** a Rust-vs-Rootbit benchmark. |

Repeat `--function NAME` (or `relative.rs::NAME`) to select roots; callees are resolved without being separately selected. `--runtime-only` skips the slow Python sBPF interpreter but still executes every fixture in actual LiteSVM. `--require-complete` fails before generating code on partial inputs. At this stage only a clean standalone scalar file can satisfy that flag; whole directories, and inputs containing unanalyzed item kinds, cannot. `--percolator` adds independent contracts for every admitted pinned upstream function. `--require-rust` fails if the original Rust comparison has not passed. Exit 0 without gates is **not** whole-repository compatibility; exit 2 is an unmet completeness/reference gate, exit 1 operational/verification failure.

## Translation contract

- Rust lexer -> conservative parser -> typed value IR -> scoped, argument-once inlining -> Rootbit compiler -> ELF -> local execution. Direct same-file calls and explicit unconditional `use crate::sibling::name` / grouped imports of public functions from declared sibling modules; root constants and local side-effect-free scalar constants. No generic Cargo/name resolution, wildcard imports, reexports, dynamic calls, recursion or arbitrary cfg expansion.
- `u8`, `u16`, `u32`, `u64`, `u128`, `i128`, `bool`; named value records, tuples, fixed arrays, field projections and construction, exhaustive simple unit-enum/integer matches; `Option<T>`, `Result<T,E>` with unit-enum E, selected checked arithmetic, min/max, short-circuit bool, casts, signed magnitude/negation/signum, simple `if let Some` returning branches, try bindings/destructuring/statements and single-parameter immutable `Option.and_then` closures. Variant inputs are not supported. `usize` is explicitly 64-bit in the research profile. Fixed arrays have 1–32 elements and must fit the 32-word aggregate limit.
- Fixed-array indexing and plain assignment are bounds-checked. Mutable locals and owned mutable parameters use separate value cells; a read snapshots the value so later writes do not corrupt prior copies. Bounded `for` loops require explicit unsigned integer types and static ranges of at most 16 iterations; canonical zero-based `while` loops require a static typed upper bound and a unique final increment. No dynamic loops, general iterators, break/continue, or recursion. Selected bitwise operations, 64-bit shifts, and unsigned population count are supported.
- Direct calls to simple unconditional inherent methods on supported records (by-value `self`, read-only `&self`, owned `mut self`) and selected associated functions are inlined. The method inventory is a candidate count, **not** complete method translation. One exclusive `&mut` reference to a mutable local is supported only for directly resolved same-file helper statements with `?`, simple non-aliasing other operands, and no standalone reference ABI. No `&mut self`, arbitrary Rust lifetimes, pointers, reference returns, or general borrow checker.
- `I256` uses the exact same hash-bound adapter profile as U256: signed comparisons, sign extension from i128, raw two's-complement conversions, magnitude with the original MIN assertion, checked signed add/sub/negation, and signed floor-division wrappers. I256 is not a general Rust operator type; signed multiplication and remaining methods are not all bound. The original Rust edge behavior is preserved rather than silently corrected.
- `U256` and internal `U512` are **not guessed Rust types**. The exact pinned wide_math source enables explicitly bound constructors/accessors, checked unsigned operations, widening schoolbook products, quotient/remainder and checked narrowing. The original loop-based `div_rem_u256` is a declared library-body adapter, not a source-lowered loop. Wrapper bodies are otherwise translated by the normal parser. The manifest distinguishes `source`, `source_with_pinned_adapters`, and `pinned_library_adapter`, and lists transitive calls, adapter operations and source identities.
- Wide arithmetic uses radix-2^32 digits, normalized checked multi-limb division (128- and 256-bit denominators, quotient bound respectively) and generic constant-denominator/known-zero-limb optimization. No protocol-name special casing in arithmetic lowering.
- Wire layout is **research-only**, not Rust memory representation nor the original on-chain account ABI: scalar little-endian u64 words, named-record fields in declaration order, tuple order, enum ordinal (validated), and Option/Result tag plus canonical zeroed inactive payload/error. Returned Rust Err/None are regular result data; Rust panics map to checked custom rejection classes. The output account is a local test fixture, not protocol state.

## Verification and observed results

See `results/v0.3/` for coverage, compiler/ELF hashes and runtime receipts. v0.1 and v0.2 receipts remain unchanged.

- Rootbit 3.7.0 commit `4238011c7e32a4922df309674d36c92acb06b314`; pinned LiteSVM 0.18.1 Playground WASM.
- 626 top-level Percolator free functions (including proof sources): **66 translated/bound** (50 v16 and 16 wide_math), 560 blocked. 47 source-only, 18 source with pinned adapters, one explicit library-body binding. 180 syntactic inherent-method candidates in v16; the historical nested-token inventory of 999 is not a method coverage measurement. 2,041 unclassified top-level tokens. No whole-crate translation.
- **8,685 / 8,685** pinned Percolator cases matched independent mathematical/value contracts in actual LiteSVM. Includes signed floor division, signed funding accumulator differences, bitmap reads/counts, liquidation close bitmap transition, loss lock predicates, checked i128 addition, and the associated V16Core margin calculation.
- 4,979 generic cases (625 scalar, 3,033 composed, 126 module, 1,195 state) matched the typed IR interpreter in LiteSVM. All 1,195 state cases also passed the Python local simulator. 18 unit tests passed; the actual installed package reports v0.3.0.
- The strict full-repository and direct upstream Rust gates returned exit code 2 as intended. No rustc executable was available here; CI is configured to run the original pinned Rust function bodies. Direct Rust comparison is **not yet observed**. The full upstream receipt used the actual LiteSVM runtime without the slow Python interpreter.
- Finite testing is not formal equivalence. LiteSVM does not report rejection post-state. The wire layout remains a research test ABI, not production Solana accounts. No deployment, signatures, RPC or real assets.

## Remaining migration work

1. Direct upstream rustc differential gate; broader cfg, remaining I256 operations, arbitrary methods/impls and trait resolution, dynamic loops, general reference/borrow semantics and larger record/array layouts.
2. Full data layouts and original Solana instruction/account ABI, composed stateful transitions, exact errors/rollback, and cross-module/type/dependency resolution.
3. Full pinned Rust crate versus complete Rootbit execution; proofs/invariants, stateful scenario replay, independent review and reproducibility. Scan the method/proof inventory separately. Do not interpret the 66/626 top-level function count as full protocol coverage.
4. Only then consider a new `percolator-rootbit` repository and deployment/release.

The CLI is on an experimental branch only. The existing manually translated research implementation and default branch were not changed.

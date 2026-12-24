# Rootbit Port CLI (research v0.2.0)

Conservative source-to-source migration from a checked Rust **value-function subset** to Rootbit. Percolator is the first real case, pinned to upstream commit `afdadecaf807ff6f39a7f752e35d0cc5b2042ae1`. The translator uses syntax, types, and direct call graphs, not function-name templates. A separately visible, hash-bound adapter implements the wide math library's primitive operations. Unknown syntax and unproved bindings remain blocked.

## Quick start

Python 3.10+, Node.js, the hash-pinned Rootbit 3.7.0 compiler and Playground LiteSVM JS/WASM are required. Rust (64-bit, overflow checks enabled) is additionally required for the direct upstream expectation gate. The pipeline uses no network or wallet. From this directory in the experimental Rootbit checkout:

```sh
./rootbit-port --help
./rootbit-port port fixtures/generic/scalars.rs --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-scalars --samples 40 --require-complete
./rootbit-port port fixtures/generic/composed.rs --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-composed --samples 60
./rootbit-port port fixtures/generic/modules --compiler ../.. \
  --svm-dir ../../docs --out /tmp/rootbit-port-modules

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
- `u8`, `u16`, `u32`, `u64`, `u128`, `i128`, `bool`; immutable named records and tuples, field projections and construction, exhaustive simple unit-enum/integer matches; `Option<T>`, `Result<T,E>` with unit-enum E, selected checked arithmetic, min/max, short-circuit bool, casts, signed magnitude/negation/signum, simple `if let Some` returning branches, try bindings/destructuring/statements and single-parameter immutable `Option.and_then` closures. Variant inputs are not supported. `usize` is 64-bit only under the exact pinned production v16 profile.
- `U256` and internal `U512` are **not guessed Rust types**. The exact pinned wide_math source enables explicitly bound constructors/accessors, checked unsigned operations, widening schoolbook products, quotient/remainder and checked narrowing. The original loop-based `div_rem_u256` is a declared library-body adapter, not a source-lowered loop. Wrapper bodies are otherwise translated by the normal parser. The manifest distinguishes `source`, `source_with_pinned_adapters`, and `pinned_library_adapter`, and lists transitive calls, adapter operations and source identities.
- Wide arithmetic uses radix-2^32 digits, normalized checked multi-limb division (128- and 256-bit denominators, quotient bound respectively) and generic constant-denominator/known-zero-limb optimization. No protocol-name special casing in arithmetic lowering.
- Wire layout is **research-only**, not Rust memory representation nor the original on-chain account ABI: scalar little-endian u64 words, named-record fields in declaration order, tuple order, enum ordinal (validated), and Option/Result tag plus canonical zeroed inactive payload/error. Returned Rust Err/None are regular result data; Rust panics map to checked custom rejection classes. The output account is a local test fixture, not protocol state.

## Verification and observed results

See `results/v0.2/` for exact coverage, compiler/ELF hashes and runtime receipts. Prior v0.1 receipts remain in `results/`.

- Compiler Rootbit 3.7.0 commit `4238011c7e32a4922df309674d36c92acb06b314`; pinned LiteSVM 0.18.1 Playground WASM.
- Five pinned Percolator source files: 626 detected top-level free functions (including proof sources), 54 translated/bound, 572 blocked; 999 nested fn tokens not analyzed and 2,041 unclassified top-level tokens. 41 v16 functions, 13 wide_math functions; 39 source-only, 14 source with pinned wide adapters, one explicit library-body binding. No whole-crate translation.
- **6,873 / 6,873** Percolator cases matched independent mathematical/value contracts in actual LiteSVM. Covers original wrappers, wide product/division, fee calculations, source-credit fee split, risk/position predicates, enum round-trip domain, Result error codes, and boundary-sized values. A full direct upstream rustc run is not observed here: rustc was unavailable and strict `--require-rust` returned code 2 as intended after local runtime verification.
- `composed.rs` and `modules/` are independently authored generic Rust fixtures, not copied protocol material. Unit tests cover recursion, ambiguous/unresolved calls, unpinned adapter rejection, match exhaustiveness, strict gates, result/option propagation and exact typed behavior. Generic runtime receipts use the typed interpreter as their oracle, not an independent Rust compiler. The installed package replayed 625 scalar, 3,033 composed and 126 cross-module cases (3,784 total); 13 Python unit tests passed. Five selected final v16 kernels also passed 428 cases on both runtime paths. The full 6,873-case receipt used actual LiteSVM with the slow Python simulator skipped.
- Finite testing is not formal equivalence, and LiteSVM does not report rejection post-state. Source parser does not substitute for rustc; assumes valid Rust with standard primitive/Option/Result semantics, simple direct binding and the declared pinned production profile. No Cargo or user script execution during scan. No deployment, signatures, RPC or real assets.

## Remaining migration work

1. Direct upstream rustc differential gate; broader syntax/semantic analysis including cfg, methods/impls, signed wide integers (I256), arrays, bounded loops, mutability and reference/borrow semantics.
2. Full data layouts and original Solana instruction/account ABI, composed stateful transitions, exact errors/rollback, and cross-module/type/dependency resolution.
3. Full pinned Rust crate versus complete Rootbit execution; proofs/invariants, stateful scenario replay, independent review and reproducibility. Scan the method/proof inventory separately. Do not interpret the 54/626 top-level function count as full protocol coverage.
4. Only then consider a new `percolator-rootbit` repository and deployment/release.

The CLI is on an experimental branch only. The existing manually translated research implementation and default branch were not changed.

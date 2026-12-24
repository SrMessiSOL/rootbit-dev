# Rootbit Port CLI (research v0.1.0)

Conservative source-to-source migration from a **small, checked scalar Rust subset** to Rootbit. The first real input is Percolator, pinned to upstream commit `afdadecaf807ff6f39a7f752e35d0cc5b2042ae1`. The translator is syntax- and type-driven, not a library of function-name templates. Unsupported constructs are reported instead of silently approximated.

## Quick start

Python 3.10+, Node.js, the hash-pinned Rootbit 3.7.0 compiler and the hash-pinned Rootbit Playground LiteSVM JS/WASM are required for the complete local pipeline. Rust is additionally required for the independent upstream Rust execution gate. No network or wallet is used by the pipeline. From this directory in the experimental Rootbit checkout:

```sh
./rootbit-port --help
# Generic standalone scalar fixture, without upstream source
./rootbit-port port fixtures/generic/scalars.rs --compiler ../.. \
    --svm-dir ../../docs --out /tmp/rootbit-port-generic --samples 40 --require-complete

# Percolator: supply a local checkout of the pinned upstream commit.
# This intentionally allows an explicitly reported partial translation.
./rootbit-port port /path/to/percolator/src --compiler ../.. \
    --svm-dir ../../docs --out /tmp/rootbit-port-percolator --percolator --require-rust
./rootbit-port benchmark /tmp/rootbit-port-percolator/verify
```

Alternatively, `python3 -m portcli` needs no installation. Build/install the Python package locally with `python3 -m pip install --no-build-isolation --no-deps .` (requires setuptools >=68 already available). Do not reuse an existing output directory. The upstream sources are **not** vendored; see `portcli/percolator-source-pins.json` for exact Git blob identities. The compiler and runtime must match the pinned bytes, not just the version string.

## Commands

| Command | Purpose |
| --- | --- |
| `scan SOURCE` | Inventory top-level free functions; report unsupported syntax and source hashes. Does not execute Rust or Cargo. |
| `translate SOURCE --out DIR` | Generate standalone Rootbit scalar programs and provenance manifest. |
| `build PORT --compiler ROOT --out DIR` | Compile the generated Rootbit into individual sBPF ELF programs. |
| `verify SOURCE --port PORT --elfs ELFS --compiler ROOT --svm-dir DIR --out DIR --local` | Regenerate source and ELF, compare typed reference and actual local execution. |
| `port SOURCE --compiler ROOT --svm-dir DIR --out DIR` | Run all of the above with both local simulators in one command; inspect the resulting verification receipt. |
| `benchmark VERIFY_DIR` | Report accepted-case actual LiteSVM CU and ELF sizes; not a Rust-vs-Rootbit comparison. |

`--function NAME` (repeatable, or `relative.rs::NAME`) selects functions. `--require-complete` rejects partial input before generating anything; currently only a single clean standalone Rust file can satisfy this flag, never a whole directory. `--percolator` additionally checks the explicitly pinned upstream source against independent mathematical contracts; `--require-rust` fails if direct upstream Rust differential execution has not passed. Exit 0 without these gates means the supported subset passed, **not** whole-repository compatibility. Exit 2 denotes an unmet completeness/reference gate; exit 1 denotes operational/verification errors.

## Language contract and limits

Pipeline: lexical inventory -> parser -> typed IR -> checked arithmetic lowering -> Rootbit compiler -> ELF -> local execution. Supported types: `u64`, `u128`, `i128`, `bool`; immutable locals, selected integer arithmetic (checked-overflow semantics), comparisons, boolean short-circuit, integer casts, signed magnitude and negation, selected checked integer methods, literal assertions, simple returns and if expressions. Each function has a test-only ABI: arguments are one or two little-endian u64 words; the result account contains corresponding words. This is **not** the original program account/instruction ABI.

The scanner is not a full Rust parser or type checker; it does not resolve Cargo dependencies, modules, names, user-defined traits/macros, custom types, cfg, generic types, lifetimes, references, mutable state, loops, nested items, or arbitrary calls. It assumes valid upstream Rust and ordinary primitive semantics. It does not measure complete Rust item coverage; the nested/unclassified counts are diagnostic token signals. Generated programs must not be integrated into production or used with real assets on the basis of this research. Local testing is finite, not a formal equivalence proof. Expected Rust panics are mapped to custom checked rejection classes; LiteSVM exposes the error (not rejection post-state). No RPC, signatures, deployment, authority modifications, or account access.

## Observed local results

- Rootbit 3.7.0 compiler commit `4238011c7e32a4922df309674d36c92acb06b314`; pinned LiteSVM 0.18.1 Playground WASM.
- Percolator: 5 pinned src files; 626 detected top-level free functions across production/proof sources, 6 translated, 620 blocked; 999 nested fn tokens not analyzed, 2,041 unclassified top-level tokens. No whole-crate translation.
- 762 cases passed on actual LiteSVM and the Rootbit local simulator, with separate mathematical contracts; six different original functions, including one pure v16 predicate. The available environment had no Rust compiler, so direct upstream Rust comparison is **not run**. Branch CI requires that comparison, but no CI result is asserted here.
- Nine independently authored generic fixture functions: 625 cases passed on both local execution paths; typed IR interpreter as reference. Six Python unit tests passed.
- Reproducible receipts under `results/` record provenance, coverage, verification and runtime metrics; generate the full per-function blocker manifest using scan. Prior hand-translated Percolator research is separate and not counted in these results.

## Remaining milestones

1. Add real Rust semantic/module analysis and direct upstream reference execution.
2. Add pure call graph, structured types, tuple/Option/Result, arrays, signed and wide math, and bounded loops with exact tests.
3. Add mutable state, account layout/instruction ABI and native Solana runtime adapters; compare complete state transitions, including rollback.
4. Run full pinned Rust crate and Rootbit differential scenarios and invariant/formal verification. Review all blocked/unclassified code. Only then evaluate a separate Percolator Rootbit repository and release.

Experimental only; no changes to the default branch or the existing handcrafted research translation.

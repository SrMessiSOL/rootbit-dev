# Rootbit v3.6 development profiles

See [the fresh finance experiment](FINANCE36.md) for the layout-specific profile.
The earlier inline experiment in INLINE36.md is historical. Use Python 3.12
and the pinned LiteSVM harness and vectors in RANGE35.md. The three flags
below each require --compact-errors. Use one profile at a time.

| Profile | Mean CU | p95 | Max | ELF bytes |
|---|---:|---:|---:|---:|
| --range-opt (3.5 reference) | 139.96325 | 359 | 616 | 8392 |
| --inline-power | 139.4459 | 357 | 561 | 8328 |
| --dense | 140.0887 | 358 | 562 | 8232 |

The speed build consumes the power accumulator in place and forwards stores
through dead copies. The dense build additionally shares nine success tails
and folds the wide ceiling and strict rounding paths into one checked
decrement. The latter saves 96 bytes and adds about 0.64 CU per input.

## Reproduction

Run from the project root. SOURCE is the prepared v3.5 replay directory with
full.csv, bad.csv and bin/. RUNNER is the decisions executable alongside
rejections. CRUST is the ELF from freeze35.json. OUT must be a fresh path.

```sh
python3.12 compare/replay36.py "$RUNNER" "$SOURCE" "$CRUST" "$OUT"
cmp "$OUT/summary.json" compare/results36.json
python3.12 compare/proof36.py "$OUT"
```

The replay checks the v3.5 inputs and the binary and output hashes for all
12 reference implementations. The rootbit key means v3.5. Each new build
adds 140,000 accepted inputs and 140,000 compact rejections. Seed 350035
is local and already known. This is separate from a jointly selected seed.
The per-operation means in results36.json are in selector order, 1 through 14.

## Evidence boundary

The validator anchors the comparison to the exact v3.5 finance ELF from
range35-proof.json. It checks the permitted rewrites at specific instruction
indices, recalculates relative branches and calls, and compares all ELF bytes.
The scaled product bound, zero exit and shared 128-bit rounding use Z3.
The register substitutions, dead-copy conditions, helper calling convention
and identical exits are checked by structural rules. Those rules, the v3.5
certificate and its assumptions remain trusted. This is translation validation
for two particular builds. It is not a machine-checked proof of the general
optimizer, arbitrary programs, transaction rollback or CPI behavior.

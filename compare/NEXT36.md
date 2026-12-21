# Rootbit v3.6 · second finance experiment

## Which results transfer?

`--bounded-ratios` is reusable independently of this benchmark. It recognizes
`muldiv_strict(x, S, x + D)` (also D + x) for a positive immutable input
with known bounds and positive literal S and D. It checks that the divisor
and both radix digits fit the selected widths. Z3 proves reconstruction of
the strict quotient before the compiler chooses this lowering. Unrecognized
expressions and insufficient bounds use the existing helper. Z3 failures
stop the optimized build. Example for the fixed-account ABI:

```
program quote
input quantity:u64
account out mut owned price:u64
require quantity >= 1
require quantity <= 100000000000
out.price = muldiv_strict(quantity,1073000000000000,quantity+30000000000)
accept
```

`--finance-next` is a separate, experimental specialization for the pinned
14-operation program. It builds on the earlier finance pass, with hand-written
sBPF lowering for swaps and liquidity, a direct vault route and fewer stores
for allowance. It does not establish a general compiler speedup. The control
in the dashboard is the unchanged `--inline-power` compiler profile.
The optional bounded-ratio rule is tested separately from both measurements.

## Measurement

The [plan](next36-plan.json) fixes the output digest and two local seeds.
Each run used 10,000 accepted inputs per selector on 12 implementations plus
a second Rootbit control. Each also tested 140,000 rejected inputs on the
specialization. Rejection costs are excluded from the table. The
[results](next36.json) contain separate seed, input, result and binary hashes.
The joint replay still requires confirmation from both projects.

| Accepted seed | Mean CU | p95 | Max | ELF bytes |
|---|---:|---:|---:|---:|
| 160496560934434 | 118.9047 | 291 | 517 | 7760 |
| 226719929974370 | 118.8050 | 291 | 500 | 7760 |

Vault Coverage uses 50 CU on both seeds. Receipt Claim and selector 9 each
cost one more CU than the general control. The small margin below 120 CU
depends on the workloads. No benchmark was run on a live network.

## Validation boundaries

The new pass requires the earlier validated finance binary. It checks all
copied instructions and relocated calls, the full selector partition and
IR output equivalence for allowance and vault under the fixed ABI. For swaps
it checks the same success outputs and guards modulo proved monotonicity,
reinvestment and earlier balance checks. For liquidity it compares symbolic
paths in both directions using abstract helper functions. A limiting deposit
can be returned directly when its reserve is at most supply. Indeed,
m = floor(x*e/r) implies (x-1)*e < m*r ≤ x*e for 0 < r ≤ e.
That makes ceil(m*r/e) = x. Zero reserves have a separate rule.
These checks rely on the prior helper contracts, fixed ABI and valid layout.
They do not prove CPI behavior or every rejection code for arbitrary inputs.

## Reproduce

Follow [the previous replay](FINANCE36.md) for prerequisites and directories.
Use a fresh output directory. The same ELF is compiled once for both seeds.

```sh
python3.12 rootbit.py --compact-errors --finance-next compare/full.root -o finance.so
python3.12 compare/fresh36.py "$RUNNER" "$MATRIX" "$ORACLE" "$OUT" --next
cmp "$OUT/summary.json" compare/next36.json
python3.12 -m unittest discover -s tests -p 'test_*36.py'
```

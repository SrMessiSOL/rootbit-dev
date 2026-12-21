# v3.6 experiment · bounded finance specialization

The compiler's opt-in `--finance-opt` pass is specific to the exact
14-selector finance layout from `--inline-power`. It contains hand-written
sBPF lowering rules and fixed block addresses. It checks the input ELF
digest and rejects other layouts. The measurements describe this specialized
program. They cannot predict speedups in arbitrary Rootbit applications.

## Fresh local replay

The ELF was frozen before drawing the two seeds in [plan36.json](plan36.json).
Each seed produced 10,000 distinct accepted inputs per operation, mixing wide
values and application samples. All 12 implementations used the same accepted
inputs, plus a second Rootbit build as a control. Each run also used 140,000
separate rejection cases on the candidate. No rejection contributes to the
accepted CU statistics. This local experiment is independent of the proposed
joint Crust replay.

| Seed | Reference mean | Specialized mean | p95 | Max | ELF bytes |
|---|---:|---:|---:|---:|---:|
| 178081963861961 | 139.4488 | 124.2207 | 350 | 517 | 7904 |
| 136155009110126 | 139.2773 | 124.0487 | 349 | 541 | 7904 |

Both runs used SHA-256
`7b0d03a1e6b900814d9453afa54d1f3c75e2746cfe3cd52cc88940369405a4b0`.
[Full results](fresh36.json) include hashes and operation means in selector
order. The candidate averages 10.93% fewer CU than the speed control, with
424 fewer bytes. Pump Purchase accounts for most of the reduction. Vault
Coverage costs 54 CU instead of 50 because it is deeper in the new tree.
On both seeds that operation ties Sated and costs 4 CU more than Crust.

## What the compiler changes

- Balance dispatch, including the out-of-range selector paths, while keeping
  the shared entry for the two swaps.
- In Add Liquidity, defer the threshold reload, use the live second quotient
  directly and store each ceiling result once. For reserve r, deposit a,
  supply e and minted quantity m, m*r ≤ a*e implies ceil(m*r/e) ≤ a.
  When r is zero the same bound follows from a ≥ 0. Keep the mode reset
  even when the first floor call is skipped.
- In Pump Purchase, bound the budget, principal and fee calculations using
  the entry guards. Skip the second correction if the first test fits.
  With D = 30000000000 and S = 1073000000000000 the strict purchase price
  is S − 1 − floor(D*S/(D+x)). Split the constant D*S into radix 2^27
  digits so both divisions and intermediate values fit 64 bits.
- For the uncapped result y, 0 < x*S − y*(D+x) ≤ D+x < S−y. Therefore
  floor(D*y/(S−y))+1 = x. When capped, use the exact inverse of the cap.

## Check and reproduce

Use Python 3.12 and z3-solver 4.13.4.0. The build invokes the checker.
It validates unchanged instruction relocations and templates, explores the
selector tree and asks Z3 to refute six arithmetic and dispatch obligations.
Any mismatch, unknown or timeout stops the build. The reference hash is
anchored to the earlier speed validation in [proof36.py](proof36.py).
The fixed ABI, arithmetic helper contract, prior certificate and correctness
of the template rules are assumptions. This is not a general compiler proof.

```sh
python3.12 rootbit.py --compact-errors --finance-opt compare/full.root -o finance.so
python3.12 -m unittest discover -s tests -p test_finance36.py
python3.12 compare/fresh36.py "$RUNNER" "$MATRIX" "$ORACLE" "$OUT"
cmp "$OUT/summary.json" compare/fresh36.json
```

MATRIX is the output directory of [replay36.py](PROFILES36.md), RUNNER
is the pinned decisions executable alongside rejections, and ORACLE is
the Lean-Rattle checkout in [RANGE35.md](RANGE35.md). OUT must be fresh.
The protocol uses the saved seeds and rebuilds the single candidate once.

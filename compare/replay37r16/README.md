# Private financial replay 16

Build the two profiles from this checkout.

```sh
python3 rootbit.py --compact-errors --finance37 --shared37 compare/full.root -o control.so
python3 rootbit.py --compact-errors --finance37 --bounded37 compare/full.root -o candidate.so
python3 compare/bounded37_check.py control.so candidate.so
```

The explicit bounded profile is currently outside the automatic selector. Earlier calibration data uses a different cohort. Both builds set r0 explicitly on success. Each run uses a single financial ELF with all 14 operations.

| Build | Mean CU | P95 | Max | ELF bytes | Strict wins | Ties | Losses |
|---|---:|---:|---:|---:|---:|---:|---:|
| Shared control |109.46720|272|604|6888|1269260|130736|4|
| Bounded |108.63463|269|601|6784|1269264|130736|0|

Each of the ten fresh seeds generates 10,000 accepted cases per operation with compare/full.py --joint. Compare the nine input values for uniqueness per selector. Two duplicates in Rent transition were replaced before any replay. prepare.log records seed, zero-based destination and source row in the last reserve seed of allseeds. Preserve the destination case number. Check inputs.sha256 after replacement.

LiteSVM uses the same eleven pinned peer ELFs as replay 15. Each receipt gives seed, implementation, ELF digest and CSV digest. The control and candidate share the same peer executions. The harness checks account output initialized with 0xff. Runtime signature checks are disabled in this simulation. The per-row reference is the minimum CU among the eleven peers. Wins by operation are based on mean CU. Vault coverage ties at 50 CU with the same ownership, bounds and subtraction checks. No universal lower bound is claimed.

The first range-only build lost three Add liquidity cases. The second build prioritizes normalized divisors with bit 63 set and high product limbs at least 2^32. The full sample was replayed after this change, so treat it as development data. Division with a high-bit divisor can take the general path even for a zero high product limb. Individual cases can therefore cost more than the control.

The checker verifies relocation, exact edits and preserved instructions on the pinned ELF. The range tests cover monotonic products and bounded quotients. They assume the shared helper implements its documented division contract. These checks do not establish end-to-end compiler equivalence.

After freezing the bounded ELF we ran an additional independent seed, 12061408774193880. Its 140,000 accepted transactions averaged 108.64816 CU with 126,880 strict wins, 13,120 ties and zero losses against the same eleven binaries. The holdout is excluded from the primary results.

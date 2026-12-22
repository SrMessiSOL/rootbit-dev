# Rootbit 3.7 private financial replay

The reference compiler starts at c759c68010f536d2d1027ecfcca8976b90fb436e. Build the two profiles from the candidate repository root.

```sh
python3 rootbit.py --compact-errors --finance37 compare/full.root -o standard.so
python3 rootbit.py --compact-errors --finance37 --suffix37 compare/full.root -o compact.so
python3 compare/suffix37_check.py standard.so compact.so
```

Use the default when average CU matters most. The optional suffix profile prioritizes binary size. Both accept arbitrary initial r0. The shortcut that assumes a zero entry register is disabled. This lowering applies only to the recognized financial binary.

| Profile | Mean CU | P95 | Maximum | ELF bytes | Wins | Ties | Losses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard | 108.62217 | 271 | 646 | 7192 | 1299995 | 100003 | 2 |
| Shared tails and scaled division | 109.46574 | 272 | 647 | 6976 | 1246308 | 153692 | 0 |

The optional pass moves zero writes to shared success paths, normalizes divisors in [2^61,2^62) with two-bit shifts, and clears the second reserve output on its empty edge. It preserves the vault subtraction sequence and all unsigned checks. Both profiles win 13 operation means outright. Vault coverage ties Crust at 50 CU. The optional build had no losses in these inputs, with more ties and fewer strict wins than standard.

## Reproduction scope

Ten new joint seeds each generate 10,000 accepted cases per operation via compare/full.py --joint. Check uniqueness using only the nine arguments per selector. No input substitutions were needed. Each participant is evaluated in LiteSVM with initial output bytes set to 0xff. The harness verifies exact post-state. Signature verification is disabled for the simulated transactions. Each reference point uses the minimum CU of eleven other pinned ELFs, with Crust identified by hash under the Rootbit loader. Competitors are unchanged from replay 13. These figures cover the financial kernels and exclude rejected transactions, production network overhead and independently deployed programs.

Receipt lines give seed, participant, ELF SHA-256 and output CSV SHA-256. The two matrices share all peer runs. An additional seed 974604902002758 exercises 140,000 invalid selectors on the optional build. Only custom failures pass this negative check.

## Validation scope

The structural check compares linked instructions, calls, success stores and branch destinations against the pinned baseline. It assumes the baseline calling convention, immutable inputs, nonaliasing between inputs and outputs, and rollback on error. It checks a specific binary layout. The arithmetic test proves that normalized division preserves the quotient for the specialized range. Differential execution and mutation tests supplement those checks. No universal equivalence claim is made.

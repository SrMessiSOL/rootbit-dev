# Public v3.7 financial replay 17

From the repository root, with the pinned Python and Z3 dependencies:

```sh
python3 rootbit.py --compact-errors --finance37 --bounded37 compare/full.root -o control.so
python3 rootbit.py --compact-errors --finance37 --compact37 compare/full.root -o candidate.so
python3 compare/replay37r17/check.py --candidate candidate.so
python3 compare/compact37_check.py control.so candidate.so
python3 compare/vault37_proof.py
```

The explicit compact37 opt-in is restricted to the measured financial layout. The automatic profile selector retains its earlier calibration. Neither build assumes a zero r0 on entry. The compact profile shares a zero-output tail for claims and vesting, replaces a rent limit with a 32-bit round trip, and places the final selector guard adjacent to block admission. The power routine relies on its single caller's base and exponent checks. An exponent of zero takes the even exit. Short divisions return directly. Floor calls start with a clear flag and ceiling calls consume only the result before overwriting the flag. These assumptions are layout-specific.

An independent arithmetic check compares checked addition and checked subtraction in Vault Coverage. The experimental image from compare/vault37_trial.py was run on the first seed only. It produced the same CU rows as the candidate, including 50 CU for all 10,000 Vault Coverage cases. The release profile keeps the original subtraction order.

## Sampling

Generate batches with compare/full.py --joint and the pinned oracle. Each seed provides 10,000 accepted cases per operation. For the main run the first ten seeds in allseeds are scored. The last is a replacement pool. For the final reserve, only the first three seeds in reserve-seeds are scored. In replacement logs the last two numbers are zero-based destination and replacement row within the respective batches. Preserve the destination index. Uniqueness is checked per operation on the nine arguments. The reserve also excludes examples seen in intermediate trials.

LiteSVM starts output bytes at 0xff and checks the complete post-state. Transaction signature verification is disabled. Results exclude rejected transactions, production overhead and other programs. The same eleven pinned peer ELFs are used throughout. The main control and candidate share peer receipts. Each receipt records seed, participant, ELF digest and CSV digest. Scenario wins compare with the lowest peer CU for the identical input. Operation wins compare means. The final reserve is separate from development results.

| Run | Mean CU | P95 | Max | Bytes | Wins | Ties | Losses |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bounded control |108.59602|269|554|6784|1269037|130963|0|
| Direct return |108.21725|264|549|6688|1269037|130963|0|
| Direct return reserve |108.25759|264|549|6688|380840|39160|0|

The direct-return build wins 13 means outright and ties Vault Coverage. The intermediate 6,696-byte build increased Add Liquidity cost. Direct returns reduced it to 265.89431 CU compared with 267.61930 in the control. No intermediate run is pooled into these results. The reserve log records one duplicate in a discarded earlier trial and none in the final reserve. These results apply only to this harness and the listed digests.

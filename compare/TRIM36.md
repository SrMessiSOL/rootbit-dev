# Local v3.6 finance experiment following issue 17

[Solizardking's report](https://github.com/SrMessiSOL/rootbit/issues/17) describes a post-link experiment on v3.5. It reports a 192-byte saving, 1.11% less compute on average and zero mismatches across two 56,000-case Crust samples. The report does not supply the exact patch or full input and output receipts. Its figures cannot be combined with ours. We used only the behavioral observations. No external code, instructions or binaries from the report entered this build.

This experiment starts from bcb60fec06a7e03e9c6bed87c617c34211b6b334. The independent opt-in lowering accepts a single pinned program layout. It does not change default compilation or the general optimizer. The original finance-next certificate runs before the extra pass. The extra pass has its own narrower checks.

## Paired LiteSVM measurements

Each build ran 10,000 accepted and 10,000 rejected fixtures per operation per seed pair. The inputs are the existing next36 corpora. These are repeat measurements, not held-out seeds. Only accepted cases contribute to the ranking. See [receipts](trim36.json) for both input digests, per-operation mean savings in selector order and raw CSV digests in baseline then candidate order.

| Accepted seed | Base CU | Trim CU | p95 | Maximum | Lower / tied / higher |
|---|---:|---:|---|---|---|
| 160496560934434 | 118.90473 | 116.75904 | 291 → 290 | 517 → 514 | 52442 / 87558 / 0 |
| 226719929974370 | 118.80504 | 116.65989 | 291 → 290 | 500 → 497 | 52555 / 87445 / 0 |

The measured ELF shrank from 7,760 to 7,560 bytes, saving 25 slots. Both builds matched every expected six-word account output and all rejection cases returned custom status 1. The two baseline CSV pairs reproduced the original hashes. The two rejection samples saved 0.3453 and 0.3536 CU per case respectively.

| Selector | Mean accepted CU saved | Reason |
|---|---:|---|
| 3 | 7 | In-place reserve arithmetic, fewer temporary copies and spills |
| 4 | 6 | Same reserve rewrite, reload the immutable deposit |
| 7 | 11.1262 | Reuse the last computed fee unless the principal changed |
| 8 | 3.6131 | Reuse the guarded quotient and omit dead temporaries |
| 11 | 1.7969 | Share the accepting store |
| 12 | 0.4997 | Keep the rounded result in its destination register |

All eight other selectors tied. The checks do not reproduce Crust's separate benchmark or establish a general speedup.

## Scope and replay

Run the following from a trusted clean checkout with Z3 installed, in an isolated environment.

~~~sh
python3 rootbit.py --compact-errors --finance-next compare/full.root -o base.so
python3 rootbit.py --compact-errors --finance-trim compare/full.root -o trim.so
python3 -m compare.trim36_check
python3 -m unittest tests.test_trim36
~~~

For each seed and each build use a separate working directory with the matching full.csv and bad.csv from next36 and the ELF as bin/rootbit/full.so. Use the reviewed Rootbit harness. Run decisions --full rootbit and rejections bin/rootbit/full.so bad.csv. Save stdout to SEED-MODE-LANE.csv using the accepted seed, base or trim, and full or bad. Run python3 compare/trim36_report.py DIRECTORY to emit the JSON. Verify hashes before interpreting results.

The checker compares successful output groups and their guards for the six changed selectors using shared helper summaries and a valid account ABI. In selector 7 the provisional principal can reach 85,005,359,058. The rounded fee exceeds available cash there. Z3 checks that after both corrections the principal cannot exceed 85,005,359,057 and that saturation implies equality. This permits replacing the two cap-reset slots with identities in the proof-only baseline. The deployed instruction bytes are never modified by the checker. This proof uses the prior quotient contract and layout. It does not certify arbitrary programs, invalid ABIs or all error paths. Repeat on fresh inputs and a separate host before release.

# Rootbit 3.7 finance replay

Two fresh LiteSVM runs cover 14 operations. Each participant received the same 10,000 accepted cases per operation per run. The matrix includes Rootbit and eleven pinned implementations. The experimental Rootbit run is a separate control.

## Accepted inputs

| Implementation | Mean CU | P95 CU | Max CU | ELF bytes |
|---|---:|---:|---:|---:|
| Rootbit | 108.847 | 271 | 574 | 7,240 |
| Crust | 154.434 | 400 | 849 | 10,184 |
| Lean-SVM | 424.374 | 937 | 5,059 | 20,904 |
| Optimized Rust | 743.162 | 2,274 | 14,727 | 14,824 |
| Optimized C | 752.506 | 2,269 | 14,856 | 15,792 |
| Sated | 753.641 | 2,293 | 15,304 | 15,672 |
| Quasar | 763.077 | 2,290 | 14,745 | 16,240 |
| Pinocchio | 778.891 | 2,330 | 14,811 | 15,392 |
| Rattle | 836.868 | 2,285 | 15,174 | 18,104 |
| TypeSOL | 849.416 | 2,522 | 14,632 | 28,136 |
| Handwritten sBPF | 996.853 | 2,722 | 17,546 | 11,288 |
| Anchor | 1,949.004 | 3,484 | 15,984 | 87,944 |

## Operation means

| Operation | Standard CU | Experimental CU | Lowest peer mean CU |
|---|---:|---:|---:|
| Wallet allowance | 54.456 | 54.456 | 57.129 |
| Receipt claim | 123.730 | 123.730 | 142.186 |
| Input-fee swap | 157.302 | 157.302 | 218.743 |
| Output-fee swap | 161.135 | 161.135 | 214.314 |
| Add liquidity | 270.192 | 270.192 | 371.156 |
| Remove liquidity | 162.538 | 162.538 | 206.035 |
| Pump purchase | 100.259 | 100.259 | 396.978 |
| Fee schedule | 142.588 | 142.588 | 183.687 |
| Vesting | 50.232 | 50.232 | 52.419 |
| Vault coverage | 50.000 | 49.000 | 50.000 |
| Rent transition | 56.114 | 56.114 | 60.625 |
| Compute budget | 62.896 | 62.896 | 66.395 |
| Leader priority | 81.000 | 81.000 | 88.000 |
| Block admission | 51.410 | 51.410 | 54.410 |

[All operation means](release37/operations.csv) · [Machine-readable totals](release37/aggregate.json)

## How to read the results

An operation win requires a lower mean than every other implementation on that operation. Input counts compare the CU of one execution with the lowest peer CU for the same input. A tie counts separately in both comparisons.

* **Standard** averaged 108.847 CU. Operations had 13 wins, 1 tie, 0 losses. Individual inputs had 259,994 wins, 20,004 ties and 2 losses.
* **Experimental** averaged 108.775 CU. Operations had 14 wins, 0 ties, 0 losses. Individual inputs had 279,994 wins, 4 ties and 2 losses.

The experimental build requires r0 to equal zero on entry. It is excluded from the ranking. The default compiler selects neither finance profile. These figures describe the pinned implementations of the financial kernel, including its compact error convention. They do not predict arbitrary program costs or compare all available compiler versions.

P95 is the nearest rank over all 280,000 accepted rows per implementation. Each Rootbit profile also rejected 280,000 invalid inputs across the two runs. Rejections do not contribute to the ranking. Neither transaction signing nor network latency is measured.

## Replay records

Both Rootbit ELF hashes were fixed before the seeds were drawn. Target and peer hashes, per-operation means and CSV digests appear in the manifests.

| Accepted seed | Rejected seed | Standard | Experimental |
|---|---|---|---|
| 300377153748466 | 300377153748467 | [Manifest](release37/300377153748466-standard.json) | [Manifest](release37/300377153748466-initialized.json) |
| 342684806868047 | 342684806868048 | [Manifest](release37/342684806868047-standard.json) | [Manifest](release37/342684806868047-initialized.json) |

The full receipt archive `Rootbit-v3.7.0-r2-LiteSVM.zip` is separate from the source tree. After extracting it, run these commands from the repository root with RECEIPTS set to its absolute path. The first four checks validate the receipts for each run. The last step recomputes the pooled metrics and compares the result to the stored aggregate.

~~~sh
set -eu
result=$(mktemp)
trap 'rm -f "$result"' EXIT
for batch in a b; do
  for profile in standard initialized; do
    python3 -ISB compare/replay37.py "$RECEIPTS/$batch/$profile"
  done
done
python3 -ISB compare/report37.py "$RECEIPTS" > "$result"
cmp "$result" compare/release37/aggregate.json
~~~

See [build steps, independent execution and proof scope](V37.md). Recomputing statistics from receipts checks the data. Independent execution also requires the pinned local runners and peer binaries.

## Add Liquidity

The previous seed 282311450444039 reproduced the two historical cases. For cases 5925 and 7371 the revised standard program measured 321 and 318 CU respectively, down from 344 and 338 CU. The same pinned peer used 335 and 337 CU. These historical cases are excluded from the new totals.

[New slower cases](release37/add-liquidity.csv) include the exact integer inputs, expected outputs and CU measurements for both profiles and Crust. Use integer parsing to preserve all 64 bits.

[Version inventory](../docs/evidence/roster37.json) separates pinned build references from observed upstream revisions. Only the listed ELF hashes are included in this comparison.

# Rootbit 3.7 · 1.4 million distinct inputs

Local standard finance profile with compact errors. The ten pseudorandom seeds were drawn before the final build. Four Rent Transition inputs repeated across seeds. The distinct run replaces only those occurrences using four common supplemental measurements per implementation. Both sets of receipts are retained. The runner checks all six output words.

The 11 peer binaries are pinned. The [upstream inventory](upstream.json) describes revisions observed separately. The new third-party toolchains and source revisions have not completed strict review and were excluded.

| Implementation | Mean CU | P95 | Maximum | ELF bytes |
|---|---:|---:|---:|---:|
| Rootbit | 108.626894 | 271 | 574 | 7,192 |
| Crust | 154.408879 | 400 | 849 | 10,184 |
| Lean-SVM | 424.182549 | 937 | 5,090 | 20,904 |
| Optimized Rust | 742.796482 | 2,274 | 14,802 | 14,824 |
| Optimized C | 752.130266 | 2,269 | 14,932 | 15,792 |
| Sated | 753.212231 | 2,293 | 15,380 | 15,672 |
| Quasar | 762.712101 | 2,290 | 14,820 | 16,240 |
| Pinocchio | 778.525000 | 2,330 | 14,886 | 15,392 |
| Rattle | 836.462891 | 2,285 | 15,315 | 18,104 |
| TypeSOL | 849.019811 | 2,522 | 14,957 | 28,136 |
| Handwritten sBPF | 996.184269 | 2,722 | 17,612 | 11,288 |
| Anchor | 1948.638727 | 3,484 | 16,061 | 87,944 |

Across inputs, the standard ELF recorded 1,299,995 outright wins, 100,001 ties and 4 losses against the fastest peer on each input. Each selector has 100,000 distinct inputs. P95 uses nearest rank.

| Operation | Rootbit mean | Best peer mean | Wins | Ties | Losses |
|---|---:|---:|---:|---:|---:|
| Wallet allowance | 54.46309 | 57.13105 | 100,000 | 0 | 0 |
| Receipt claim | 123.72247 | 142.19331 | 100,000 | 0 | 0 |
| Input-fee swap | 157.30900 | 218.71354 | 100,000 | 0 | 0 |
| Output-fee swap | 161.15340 | 214.31356 | 100,000 | 0 | 0 |
| Add liquidity | 268.67096 | 371.42374 | 99,996 | 0 | 4 |
| Remove liquidity | 162.52394 | 205.95740 | 100,000 | 0 | 0 |
| Pump purchase | 99.73544 | 396.94053 | 100,000 | 0 | 0 |
| Fee schedule | 142.25954 | 183.19831 | 99,999 | 1 | 0 |
| Vesting | 49.51077 | 52.40656 | 100,000 | 0 | 0 |
| Vault coverage | 50.00000 | 50.00000 | 0 | 100,000 | 0 |
| Rent transition | 56.12123 | 60.64014 | 100,000 | 0 | 0 |
| Compute budget | 62.89835 | 66.39785 | 100,000 | 0 | 0 |
| Leader priority | 81.00000 | 88.00000 | 100,000 | 0 | 0 |
| Block admission | 51.40832 | 54.40832 | 100,000 | 0 | 0 |

## Slower cases

| Seed | Operation | Case | Rootbit CU | Fastest CU | Peer |
|---|---|---:|---:|---:|---|
| 335566667696660 | Add liquidity | 795 | 335 | 332 | crust |
| 409652109639602 | Add liquidity | 2419 | 334 | 332 | crust |
| 295378871279699 | Add liquidity | 9005 | 336 | 335 | crust |
| 338441635662369 | Add liquidity | 7737 | 334 | 332 | crust |

## Evidence

The standard program accepts arbitrary r0 at entry. The experimental zero-register profile is excluded. The linked checks compare the five divisor regions of Receipt Claim and Remove Liquidity against their source formulas under the pinned floor-helper contract. The proof relies on arithmetic witnesses and a fixed account layout. It does not prove the entire helper implementation. The initial attempt to remove a flag write failed and was discarded. A regression test exercises the old flag value.

Extract the separate archive and run the following from its root. Compare the regenerated files against the signed source tree. Replaying receipts checks the recorded data and does not execute the pinned programs.

~~~sh
python3 -ISB compare/million37.py . > original.json
cmp results.json original.json
python3 -ISB compare/million37.py . --distinct > distinct.json
cmp unique.json distinct.json
~~~

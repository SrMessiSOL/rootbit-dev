# Rootbit 3.7 public development checkpoint

Continue on [rootbit-dev](https://github.com/SrMessiSOL/rootbit-dev/tree/development/v3.7) branch `development/v3.7`. Older branch names retain the word `private` for link compatibility. All branches are publicly readable. The last compiler commit is `96ad09a4a445caaccff39a4136c6896076805c4f`. The branch includes the approved issue 4 work from `59044f8`. The public ancestry goes through `ec5fd4d`. Public work since that snapshot needs separate review. This is a development candidate. Integration into upstream main and a tagged release require separate decisions.

## Reproduce the compiler result

Use a trusted Linux environment with Python 3.10, Git and the pinned Z3 dependency. Check the manifest from a clean clone.

```sh
sha256sum --quiet -c SHA256SUMS
python3 rootbit.py --compact-errors --finance37 --compact37 compare/full.root -o /tmp/rootbit-compact37.so
python3 compare/replay37r17/check.py --candidate /tmp/rootbit-compact37.so
```

Expected ELF size is 6,688 bytes. Expected SHA-256 is `cabe6534142f7912e505b28b8afcb37e331412b02bace5c89748c53ed5b4f4b4`.

[Replay 17](compare/replay37r17/README.md) contains the build commands, results, seeds and digest receipts. The final profile is explicit. It averaged 108.21725 CU over 1,400,000 inputs. The separate 420,000-input reserve averaged 108.25759 CU. Both recorded zero losses against the lowest of eleven peer scores and tied Vault Coverage at 50 CU. The isolated maintainer regression passed 234 tests. See [issue 4 verification](compare/replay37r16/issue4.md) and [ABI draft](protocols/rootbit-abi-1/README.md).

## Next work

Investigate global instruction costs, register allocation and the remaining Vault Coverage tie without changing entry assumptions or dropping checks. Compare against the same control on fresh inputs. Preserve a separate holdout. Targets still open are below 105 mean CU and 14 outright operation wins.

Read AGENTS.md and work/strict-room/README.md before external review. Reestablish disposable isolated environments on the new device. The review utilities alone do not provide independent agents. Keep external code out of the maintainer checkout. Previous regression excluded test_clockvar_verify.py, test_dev_and_client_fixes.py and test_frontend_project_fixes.py. The local signing key, VM images, model weights, raw scenario CSVs, external ELF cache and credentials stay off GitHub. Full peer replay needs independently provisioned pinned artifacts. GitHub Actions is disabled on this development repository.

## Check the evidence without running competitors

Run `python3 -ISB compare/replay37r17/check.py` to compare the participant lists, seed sets, ELF digests, row counts and means recorded in the summaries. This checks consistency only. The raw results and external programs are not included. The three lists contain 120 control, 120 candidate and 36 reserve receipts, with peer runs shared between the first two.

The development repository is public. Coordinate with the open ABI and session-coordination drafts before editing their files. The proposed OS is a design discussion only. Keep compiler changes independent of that project. Greptile remains advisory. Accept external PRs for review without automatic closure. See AGENTS.md for isolation and approval requirements.

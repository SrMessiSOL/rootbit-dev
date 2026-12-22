# Vault runtime conformance (proposed)

runtime-vectors.json records source-derived expected outcomes, not measured VM results. The source blob pins vault.root. Use a trusted compiler revision and record the ELF SHA-256, VM version, program ID, transaction outcome, custom error (if any), and full vault data before and after. Use distinct valid account keys, required signatures, writable privileges, and program-owned vault data of the declared size. Set the holder to the instruction owner or a different key according to each case. Encode all u64 values exactly. Set bump to zero; this fixture does not check it.

For each success, compare the entire account data to the initial bytes with only the balance field replaced by the expected little-endian value. For failures, verify the vault data is unchanged. Transaction fees are outside this comparison. The explicit error precedence follows the source: zero amount, then holder mismatch, then insufficient balance. Do not interpret a VM infrastructure failure as a matching custom error.

Missing signatures, incorrect account ownership, malformed account data and invalid instruction lengths belong to a separate entry-validation suite. Their exact error behavior is not specified by this source-level vector set; establish it from the pinned compiler and VM contract before assigning expected codes. This fixture performs no SPL token transfer or PDA derivation.

The eleven cases were checked against a source-derived arithmetic model, not executed in LiteSVM. Keep external executables out of the maintainer environment and follow AGENTS.md. Report encoding and runtime conformance independently.

## Maintainer execution

From a trusted isolated checkout at the PR head with provisioned dependencies:

```sh
python3 rootbit.py protocols/rootbit-abi-1/vault.root -o /tmp/abi-vault.so
sha256sum /tmp/abi-vault.so
python3 -c 'import json; d=json.load(open("protocols/rootbit-abi-1/runtime-vectors.json")); print("\n".join(",".join([c["id"],c["amount"],c["balance"],str(c["holderMatchesOwner"]).lower(),str(c["expected"]["customError"] or 0),c["expected"]["balance"]]) for c in d["cases"]))' > /tmp/abi-vault.csv
cargo run --offline --locked --manifest-path suite/harness/Cargo.toml --bin abi_vault -- /tmp/abi-vault.so /tmp/abi-vault.csv
```

The binary is uncompiled and unexecuted as of this change. Entry-validation mutations are not implemented by this binary. Record compiler flags, revision, ELF digest and actual output; do not treat the source model as VM evidence.

## Entry replay and combined verification

After building the ELF and provisioning the locked dependencies as above, run:

```sh
python3 protocols/rootbit-abi-1/test_receipt.py
python3 protocols/rootbit-abi-1/check.py --client
python3 protocols/rootbit-abi-1/replay.py
cargo run --offline --locked --manifest-path suite/harness/Cargo.toml --bin abi_vault -- /tmp/abi-vault.so --entry
```

The entry mode includes a baseline control and twelve mutations. Its debug transaction outcomes are preliminary evidence; paired controls and explicit invocation classification are still required before claiming full entry conformance. Keep all execution evidence tied to the exact PR head. Do not merge until the existing review and signature requirements are satisfied.

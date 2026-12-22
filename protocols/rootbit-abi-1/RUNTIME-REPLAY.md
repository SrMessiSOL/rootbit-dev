# Vault runtime conformance (proposed)

runtime-vectors.json records source-derived expected outcomes, not measured VM results. The source blob pins vault.root. Use a trusted compiler revision and record the ELF SHA-256, VM version, program ID, transaction outcome, custom error (if any), and full vault data before and after. Use distinct valid account keys, required signatures, writable privileges, and program-owned vault data of the declared size. Set the holder to the instruction owner or a different key according to each case. Encode all u64 values exactly. Set bump to zero; this fixture does not check it.

For each success, compare the entire account data to the initial bytes with only the balance field replaced by the expected little-endian value. For failures, verify the vault data is unchanged. Transaction fees are outside this comparison. The explicit error precedence follows the source: zero amount, then holder mismatch, then insufficient balance. Do not interpret a VM infrastructure failure as a matching custom error.

Missing signatures, incorrect account ownership, malformed account data and invalid instruction lengths belong to a separate entry-validation suite. Their exact error behavior is not specified by this source-level vector set; establish it from the pinned compiler and VM contract before assigning expected codes. This fixture performs no SPL token transfer or PDA derivation.

The eleven cases were checked against a source-derived arithmetic model, not executed in LiteSVM. Keep external executables out of the maintainer environment and follow AGENTS.md. Report encoding and runtime conformance independently.

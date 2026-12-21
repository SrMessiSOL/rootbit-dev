# Token-2022 support

[Catalog](catalog.csv) covers all 27 non-reserved extension IDs in spl-token-2022-interface 2.1.0. Run bash token22/run.sh to compare the catalog with the SDK, check 27 synthetic layouts and truncations, and execute the [fee transfer](../examples/v09/fee.root) in LiteSVM. The inspector accepts an account or mint binary, without the Solana loader header. Run cargo +stable run --locked --manifest-path token22/Cargo.toml -- mint FILE to inspect a mint.

The compiler validates account ownership, initialization and account type, and emits a bounded TLV search for named presence or payload reads. These queries validate the requested payload bounds. They stop at a match and do not audit the complete account. The separate Rust inspector checks duplicate tags, scope and fixed lengths. It treats variable metadata and confidential payloads as opaque.

transfer_fee_checked takes the transfer_checked arguments plus expected fee. The test debits 100, credits 99 and verifies one unit withheld. It also rejects a wrong fee via CPI and short data before CPI. transfer_checked and transfer_fee_checked support trailing, explicitly declared Token-2022 hook accounts in caller-supplied order with read or mut permissions. The compiler does not resolve extra account metas automatically. Verify hook program identity and extra accounts before authorizing a transfer.

**Limits.** This release has layout coverage, not complete semantic coverage. It does not implement every extension instruction, confidential proof generation, metadata mutation, on-chain hook resolution or multisig workflows. The fee test is the only new extension-specific live program interaction tested in the local VM. Verify mint-specific policy, net transfers and extension combinations independently.

For client-side resolution from raw account snapshots see [the hook helper](../hooks/README.md).

## Query modes in 3.7

The tags `delegate_option` and `close_authority_option` are read-only little-endian u32 values at payload offsets 72 and 129. Both `token` and `token2022` expose them. Check the entire value before interpreting the tag. These fields do not introduce a new user-declared integer type.

```text
program no_delegate
account source token2022
require source.delegate_option == 0
require source.close_authority_option == 0
accept
```

| Strict by default | Explicit compatibility | Result |
|---|---|---|
| `has_extension` | `has_extension_compat` | 1 for present, 0 for absent |
| `extension_u8` | `extension_u8_compat` | One byte at the requested payload offset |
| `extension_u64` | `extension_u64_compat` | Eight little-endian bytes at the requested payload offset |

```text
program check_fee
account source token2022
require has_extension_compat(source, TransferFeeAmount) == 1
require extension_u64_compat(source, TransferFeeAmount, 0) == 0
accept
```

An unknown nonzero ID encountered before the requested field fails in strict mode. Compatibility mode can skip that record only when its complete header and declared payload fit. Neither mode skips a truncated record. Both stop at a match or a zero ID, and both enforce the existing scan limit. A missing field fails a payload read. A one-byte remainder now fails with error 7 even for a presence query. Empty remaining data means absence.

Use compatibility mode only if your program can safely ignore other extensions. A successful lookup establishes no policy about records after the match.

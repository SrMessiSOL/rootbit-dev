# rootbit-abi-1 · native instruction profile

Draft 2 for interoperability testing. This document defines the native instruction subset of the compiler manifest. A conforming producer or consumer MUST implement the rules below. The profile does not claim support for every compiler extension. The fixture is an encoding example, not a deployed transfer program.

## Manifest

A document is UTF-8 JSON with unique object keys, format `rootbit-abi-1`, and one instruction named by `program`. Names are case sensitive ASCII identifiers. Each starts with a letter or underscore, followed by letters, digits or underscores. Arrays preserve order. Numbers in the manifest are integers. Validate the structure with [schema.json](schema.json) and the cross-field constraints in [check.py](check.py). Unknown formats and unsupported semantics MUST be rejected. Metadata outside this profile needs a separate agreement.

## Wire bytes

`instructionBytes` is the exact length. Start with zero bytes. Each input has a unique name and a zero-based byte offset. Regions MUST fit and MUST NOT overlap. Gaps and trailing padding remain zero. Native encoders MUST NOT prepend a discriminator, version, length, or program address. A client using an Anchor IDL with a discriminator is using a different encoding.

| Input | Bytes | Encoding |
|---|---:|---|
| u8 | 1 | Unsigned integer, 0 through 255 |
| u64 | 8 | Unsigned little-endian, 0 through 18446744073709551615 |
| pubkey | 32 | Raw bytes in supplied order |

Reject missing values, out-of-range integers, lossy numeric conversions and keys of the wrong length. Test vectors use canonical decimal strings for u64 and lower-case hexadecimal for keys. Parse the decimal string into an exact integer before passing it to a generated client. Compiler exports are packed. An adapter reading a sparse layout MUST respect the offsets or explicitly reject it.

## Accounts and errors

Emit one meta per account in array order. Use `signer` and `writable` booleans, never inferred privileges. If present, flags must agree with these fields. Require distinct names and distinct 32-byte keys. Address resolution, account storage, signing and PDA derivation are outside this profile. This profile uses externally supplied keys, null or absent addresses, and no PDA definitions. Draft 2 also accepts fixed account layouts. Fields have unique names other than `key` and `owner`, explicit byte offsets and nonoverlapping regions within the declared size. Field types follow the input width rules. The `owned` flag describes an ownership check and adds no transaction privileges. Program ID is supplied separately.

`errors` is an optional object mapping names to distinct compiler-defined custom codes in [16, 2147483647]. Preserve codes exactly. Never add 6000. Zero denotes success. Codes 1 through 15 are reserved by Rootbit. Preserve unrecognized numeric failures. Message-bearing lists and codes outside the custom range may be tested as adapter extensions but cannot be claimed as source round trips.

## Conformance

With Python 3.10+ and jsonschema 3.2+ installed, from the project root, run `python3 protocols/rootbit-abi-1/check.py`. It checks the vectors independently, reproduces the manifest from source, and exercises negative cases. With Node.js installed, run `python3 protocols/rootbit-abi-1/check.py --client` to compare generated JavaScript as well. Only run the compiler and clients from a trusted checkout.

The reference example uses a high-bit quantity to detect accidental signed conversion. Compare byte length, every byte, each ordered meta and all error mappings separately. Third-party implementations can consume the JSON files without running Rootbit tooling. Report the producer revision, fixture revision, client language and unsupported features. Incompatible wire changes require a new format identifier.

Thanks to Solizardking for documenting the Crust adapter and proposing a pinned replay in [issue 27](https://github.com/SrMessiSOL/rootbit/issues/27).

## Interoperability replay

The Crust [v2 vectors](https://github.com/Solizardking/Crust/blob/df615812097fbf4ccc3faedf44d5445e94801685/fixtures/rootbit-abi-1/v2/expected-vectors.json) are a second conformance target. Account data uses `holder` at offset 9 because `owner` is reserved for account metadata. The instruction input at offset 9 may still be named `owner`. The three native error codes stay at 16, 17 and 18. Lists with message strings and renumbered errors belong to an adapter.

An independent Rootbit declaration compiled on ec5fd4d and the private candidate produced the same 1,513-byte JSON as Crust v2 (SHA-256 `5e0403671df2250ee5ce96f05740bb9e0979e336c6e620519879ed81519c522b`). Both generated JavaScript clients matched the 41 wire bytes, four ordered account keys and eight signer/writable flags. This check covers the published data. It does not certify a Crust executable or prove vault behavior.

### Draft for a joint replay

Crust, Rattle, Sated and other clients can implement the same data-only test. Generate a receipt independently from the pinned fixture and record the client version and commit separately. Compare against `receipt.json` with `python3 protocols/rootbit-abi-1/replay.py --peer FILE`. The command rebuilds the Rootbit client and compares its JavaScript output to a Python encoder before checking the peer file. Only JSON data crosses the boundary. Reject duplicate keys, preserve boolean flags and decimal u64 strings, and compare arrays in order. Object field order and whitespace are immaterial.

The 32 cases cross eight amounts (including neighbors of 2^53) with four bump bytes. Each uses 32 owner bytes of 0x42 and four distinct account keys. Report any mismatch with case index, field, expected and actual values. Only the single published Crust vector has been compared externally by data. The remaining cases await an independent receipt.

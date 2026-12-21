# Rootbit 3.6 local finance experiment

Build from the root with `python3 rootbit.py --compact-errors --finance-compact compare/full.root -o candidate.so`. The opt-in pass recognizes one exact preimage. It delays loads, writes constants directly, reduces copies on capped paths and removes a helper mode unused by this image. Its binary is specific to this workload. Run `python3 -m unittest tests.test_trim36` with Z3 installed.

[Measurements](compact36.json) cover two fresh seeds used during development. They are not blinded holdouts. Each seed supplies 10,000 accepted inputs per selector shared by 12 builds plus 10,000 invalid inputs per selector for Rootbit. The harness uses the Rootbit slot to load Crust separately. Ranking uses accepted mean CU with equal selector weights. Lead is the lowest competing mean less Rootbit's mean. Percentiles use nearest rank. Competitor hashes come from next36.json. No claim about later upstream revisions or joint reproduction is intended.

Run `python3 -IS compare/compact36_report.py /path/to/extracted-receipts` from the repository root. The checker validates CSV hashes, binary identities recorded in the logs, row order, sizes and rejection status. The logs are local records, not independent attestations. The success-path comparison checks trim against compact with abstract arithmetic helpers. It does not certify arbitrary programs or prove all rejected inputs.

## Independent implementations

- Issues 7 and 18 have expression and custom-error regression tests in test_typed_expressions and test_error_profiles.
- For PR 3 the raw delegate_option and close_authority_option tags use little-endian four-byte reads at SPL data offsets 72 and 129. Explicitly check for 0 or 1 before interpreting them. The compiler exposes no new general input type.
- For PR 12 strict TLV readers remain the default. Opt into has_extension_compat, extension_u8_compat or extension_u64_compat to skip unknown IDs while traversing records. Header, payload and step limits still apply. A successful lookup does not validate the entire account or establish support for skipped features. Token tests check emitted code and layout only.
- For PR 5 the local replay uses the existing pinned Crust artifact. Independent builds across hosts remain pending.

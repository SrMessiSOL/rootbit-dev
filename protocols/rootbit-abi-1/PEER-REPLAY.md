# Independent peer replay

Use peer-inputs.json and the pinned public Crust v2 manifest (revision df615812097fbf4ccc3faedf44d5445e94801685, manifest SHA-256 given in peer-inputs.json). The input file intentionally excludes expected wire bytes, privileges and error mappings. Derive these from your own implementation and the manifest, not from Rootbit's reference receipt. This is a reproducibility exercise, not a blind challenge: reference outputs may already be known.

Produce a UTF-8 JSON object with profile, manifest (SHA-256 of original manifest bytes), errors (name-to-integer map), and cases (in supplied order). Each case contains args (unchanged input object), wire (lowercase hex of the complete native instruction), and metas (ordered arrays of account name, lowercase hex key, signer boolean, writable boolean). Use exact integer parsing for decimal amount strings. Derive metas and errors from the manifest. No discriminator prefix. Do not add fields to the receipt; provide implementation name, version, full revision, execution command and environment separately.

Return only the JSON receipt and provenance text; no executable artifacts are required. Maintainers compare using the existing replay.py --peer FILE in a trusted isolated environment, subject to AGENTS.md. Report mismatches rather than editing the peer output. A matching receipt establishes encoding conformance for these cases, not program correctness or security.

This package is staged privately for review. Do not publish it or any private compiler artifacts without approval.

## Validation levels

Validate receipt shape against receipt.schema.json (JSON Schema Draft 7). This schema is specific to the pinned vault fixture, not a general ABI manifest schema. Reject duplicate JSON keys before schema validation. Schema validation does not establish the exact u64 upper bound, ordered case identity, or semantic correspondence between arguments, wire and metas; the existing replay comparison is required for those checks. The schema includes expected error codes and is a post-generation validation aid, not an input-only fixture.

Report encoding conformance separately from runtime behavior. Runtime tests require a pinned program ELF and trusted execution environment, with separately recorded success/failure results and state changes. A receipt alone does not establish runtime conformance.

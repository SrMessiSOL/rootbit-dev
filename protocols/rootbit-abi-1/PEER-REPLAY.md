# Independent peer replay

Use peer-inputs.json and the pinned public Crust v2 manifest (revision df615812097fbf4ccc3faedf44d5445e94801685, manifest SHA-256 given in peer-inputs.json). The input file intentionally excludes expected wire bytes, privileges and error mappings. Derive these from your own implementation and the manifest, not from Rootbit's reference receipt. This is a reproducibility exercise, not a blind challenge: reference outputs may already be known.

Produce a UTF-8 JSON object with profile, manifest (SHA-256 of original manifest bytes), errors (name-to-integer map), and cases (in supplied order). Each case contains args (unchanged input object), wire (lowercase hex of the complete native instruction), and metas (ordered arrays of account name, lowercase hex key, signer boolean, writable boolean). Use exact integer parsing for decimal amount strings. Derive metas and errors from the manifest. No discriminator prefix. Do not add fields to the receipt; provide implementation name, version, full revision, execution command and environment separately.

Return only the JSON receipt and provenance text; no executable artifacts are required. Maintainers compare using the existing replay.py --peer FILE in a trusted isolated environment, subject to AGENTS.md. Report mismatches rather than editing the peer output. A matching receipt establishes encoding conformance for these cases, not program correctness or security.

This package is staged privately for review. Do not publish it or any private compiler artifacts without approval.

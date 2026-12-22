# Entry-validation conformance (proposed)

Use the successful partial withdrawal as a control. Pin compiler revision, flags, ELF digest and VM version. Mutate one condition per case and record raw outcome, invocation evidence and full vault data before and after.

| Case | Mutation | Expected observation |
|---|---|---|
| E01 | Authority signature absent | Rejection, unchanged vault |
| E02 | Delegate signature absent | Rejection, unchanged vault |
| E03 | Authority read-only | Rejection, unchanged vault |
| E04 | Vault read-only | Rejection, unchanged vault |
| E05 | Incorrect vault program owner | Rejection, unchanged vault |
| E06 | Duplicate account keys | Rejection, unchanged vault |
| E07 | Short vault data | Characterize rejection |
| E08 | Extra vault data | Characterize acceptance policy |
| E09 | Short instruction | Characterize rejection |
| E10 | Extra instruction bytes | Characterize acceptance policy |
| E11 | Missing final account | Characterize rejection |
| E12 | Extra distinct account | Characterize acceptance policy |

Distinguish transaction rejection before invocation from program-returned errors. Do not infer exact reserved error codes or decoder length policies before measuring them. Canonical ABI encoding and decoder tolerance are separate properties. Run only in a trusted local isolated environment under AGENTS.md. These are proposed cases, not measured results.

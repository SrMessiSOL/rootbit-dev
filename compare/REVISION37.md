# Finance 3.7 review notes

## What changed

The finance lowerer checks the exact compact input before rewriting it. Four changes apply to that registered kernel.

1. Vesting is dispatched before the remaining high selectors. The value of r0 on entry is unconstrained in the standard profile.
2. Rent transition shares the product of the price and the multiplier. The input bounds cap this product at twice the maximum unsigned 32-bit value.
3. Add Liquidity uses the zero status returned by a successful first floor division for the second floor. A separate initialization covers the path without the first call.
4. For a divisor d between 2^62 inclusive and 2^63 exclusive, floor((2^64−1)/d) is either 2 or 3. Doubling d sets its top bit without overflow. Doubling the dividend requires a carry from the low limb. The high limb stays below the new divisor. This preserves the quotient, including the case where the caller already applied the ceiling adjustment.

The tradeoff is 56 extra bytes in the standard ELF. The faster division branch does not apply to every input. The verification scripts reject unknown solver results.

## Scope

The 14 arithmetic checks and generated execution tests cover different claims. Arithmetic checks assume Euclidean division witnesses. The executable boundary tests exercise those assumptions on concrete sBPF programs. The symbolic comparison uses contracts for shared helpers. The two selectors that changed quotient decomposition still need a complete proof connecting the emitted instructions to the witnesses.

## Updating the roster

[The inventory](../docs/evidence/roster37.json) records the exact binary identity of each measured implementation. The observed field tracks newer candidate references separately. For the three native ports it records a platform-tools release, which alone does not determine a binary.

A replacement build needs an independently reviewed source snapshot, the same full-kernel ABI, an isolated reproducible build, a matching oracle result and a new recorded digest. The TypeSOL, Pinocchio, Crust, Sated, Lean-SVM and platform-tools references differ from the measured recipe. Quasar, Rattle and Anchor match the checked references. This comparison makes no claim about the performance of unmeasured revisions.

## Same-input control

[Paired operation means](release37/paired.csv) use the earlier development seed 282311450444039, with byte-identical inputs. Across 140,000 invocations, standard finance dropped from 109.140 to 108.852 CU. The nearest-rank P95 stayed at 271 CU and the maximum stayed at 478 CU. There were 19,792 improvements, 119,454 unchanged cases and 754 increases. Only the two new seeds contribute to the dashboard.

# Arithmetic milestone 1: full-width checked math

Independent educational research port of the unsigned mathematical helper
contracts in Percolator v16.9.1's `src/wide_math.rs`.

All programs use little-endian 64-bit limbs at their synthetic instruction
ABI (and a writable, signer-owned synthetic result account). Internally they
use radix B = 2^32. They do not read or modify an actual Percolator market,
portfolio, oracle, or token account, and require no transaction submission.

## Implemented domains

| Kernel | Mathematical contract | Research failure |
|---|---|---|
| u256_add | a + b, q fits U256 | 101 overflow |
| u256_sub | a - b, q >= 0 | 102 underflow |
| u256_cmp | compare full a and b | relation 0/1/2 |
| widening_mul_radix32 | U128 x U128 to U256 | none on valid input |
| u256_widening_mul | U256 x U256 to U512 | none on valid input |
| u256_div_u64 | U256 div/rem U64 | 100 zero divisor |
| u512_div_u64 | U512 div/rem U64 | 100 zero divisor |
| u256_div_step | one restoring bit division round | 100, 103, 104 |
| u256_div_digit_normalized | one radix-B round, d >= 2^255 | 100, 103, 104, 107 |
| u512_div_u256_normalized | complete checked U512 div/rem U256, normalized divisor | 100, 107, 108 |
| u512_div_u256 | complete checked U512 div/rem U256, arbitrary nonzero divisor | 100, 108 |
| u256_mul_div_floor_rem | exact a*b/d floor plus remainder, checked U256 quotient | 100, 108 |
| u256_mul_div_ceil | exact a*b/d ceiling, checked U256 quotient | 100, 108, 109 |

Status 103 denotes an invalid bit/digit; 104 an unreduced remainder;
107 an unnormalized divisor for the normalized-only helpers; 108 a
quotient wider than U256; 109 a ceiling increment wider than U256. Internal
arithmetic consistency guards fail with status 105 or 106. These are research
status codes, not upstream Rust/Percolator codes. Rejections are checked
separately from numeric equality. The optional correction count is diagnostic
telemetry, not an upstream output.

### Arithmetic argument (not a machine-checked proof)

1. **Exact product.** Write each operand in radix B, 32 bits per digit.
   The schoolbook recurrence is `t = a_i*b_j + result_(i+j) + carry`.
   Every operand digit and carry is at most B-1, so
   t <= (B-1)^2 + 2(B-1) = B^2-1. This fits exactly in a checked u64.
   Modulo/division by B extracts the digit/carry. The last carry writes
   a not-yet-touched digit. Recombining pairs yields exact u64 limbs.
2. **Checked quotient width.** For an unsigned 512-bit input N and nonzero
   256-bit divisor D, floor(N/D) is smaller than 2^256 iff
   floor(N/2^256) < D. The full division rejects otherwise. This is also
   why left normalizing N along with D cannot exceed 512 bits: with
   shift s = 256 - bit_length(D), N*2^s < (D*2^s)*2^256 < 2^512.
3. **Normalize.** Shift whole radix digits first, then multiply by a
   power of two at most 2^31 so the divisor's top digit is at least B/2.
   Shift the numerator by the same amount. Every digit scaling product
   plus carry fits in u64; nonzero discarded digits and carries are
   explicitly rejected.
4. **Exact quotient-digit estimate.** In one normalized round with N'
   = r*B + digit, where r<D, its true quotient digit q is in [0,B-1].
   Let v = floor(D/B^7) >= B/2. The estimate is
   qhat = min(B-1, floor(floor(N'/B^7)/v)). Since D >= v*B^7, qhat >= q.
   Also N' < (q+1)*D < (q+1)*(v+1)*B^7, hence the uncapped estimate is
   strictly below q+1+(q+1)/v <= q+3. Therefore qhat-q is at most two.
   Compute qhat*D exactly and reduce the estimate while its product is
   larger than N', up to two times. Form N'-qhat*D, explicitly check
   subtraction carries, and require the resulting remainder < D.
   These checks establish the returned digit and remainder for the round.
5. **Finish.** Start with the high 256 bits as a reduced remainder and
   process the eight lower radix digits. Unscale the remainder exactly,
   rejecting nonzero discarded terms, and recheck its range. The ceiling
   helper increments the floor iff remainder != 0 and rejects carry beyond
   U256. The multiplication and full division run inside the same compiled
   program for the two fused mul/div helpers; no host composition is
   required for those programs.

This argument describes source-level arithmetic. It does not establish
compiler correctness, verified Solana runtime semantics, or equivalence
of a complete production financial protocol.

## Evidence and limitations

- `results.json`: original arithmetic checkpoint (4,360 cases).
- `results-wide.json`: extended wide kernels, paired original/optimized
  multiplier, and eight 512-round host-composed products/divisions.
- `results-full.json`: complete normalized and arbitrary division and
  fused floor/remainder/ceiling single-ELF operations, including explicit
  zero/width/rounding rejections and the 0/1/2 correction-digit paths.
- `tools/gen_limbs.py --check` verifies that the generated Rootbit sources
  exactly match the deterministic generator.
- Only the pinned Rootbit offline instruction simulator and Python integer
  oracle were executed here. A separate Rust oracle harness was prepared,
  but no Rust toolchain was available in this environment and it has not
  been compiled or run. No LiteSVM, actual validator CU, Kani, Z3 or
  formal compiler-equivalence claim is made.
- All accepted counts and instruction metrics are from synthetic arithmetic
  cases. Failure-state retention reflects simulator-modeled rollback.
- The exact integer type/accepted input domain and the rounding semantics
  are the intended mathematical correspondence, not an ABI-compatible
  port. Production signing, account layouts, fee/funding/PnL transitions,
  and on-chain wrappers are outside this checkpoint.
- The general division uses static source expansion because this pinned
  Rootbit compiler is loop-free at source level. The full ELFs are sizable
  and unoptimized; future native bounded multi-limb primitives may reduce
  them. No claim of beating the upstream whole-program implementation.

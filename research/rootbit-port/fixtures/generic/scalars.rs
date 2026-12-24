// Original generic fixtures, unrelated to Percolator function names.
pub fn accumulated_balance(a: u128, b: u128) -> u128 {
    a.checked_add(b).expect("overflow")
}
pub fn checked_difference(a: u64, b: u64) -> u64 {
    a - b
}
pub fn conservative_ratio(a: u128, b: u128) -> u128 {
    assert!(b != 0, "denominator");
    let q = a / b;
    if a % b != 0 { q + 1 } else { q }
}
pub fn safe_short_circuit(a: u128, b: u128) -> bool {
    b != 0 && a / b > 0
}
pub fn generic_fallback(a: u64, b: u64) -> u64 {
    a.checked_mul(b).unwrap_or(u64::MAX)
}
pub fn signed_magnitude(a: i128) -> u128 {
    a.unsigned_abs()
}
pub fn signed_negation(a: i128) -> i128 {
    -a
}
pub fn narrowed(a: u128) -> u64 {
    a as u64
}
pub fn conditional_return(a: u64, b: bool) -> u64 {
    if b { return a; }
    a + 1
}

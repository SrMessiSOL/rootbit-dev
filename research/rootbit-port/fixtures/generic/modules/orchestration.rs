use crate::arithmetic::bounded_units;
use crate::UNIT;
pub fn scaled_units(amount: u128) -> Option<u128> {
    let value = bounded_units(amount);
    value.checked_mul(UNIT).and_then(|result| result.checked_add(1))
}

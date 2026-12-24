use crate::{UNIT, LIMIT};
pub fn bounded_units(amount: u128) -> u128 {
    (amount / UNIT).min(LIMIT)
}

// Authored scalar/record fixture; no dependence on Percolator names.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Pair {
    pub left: u128,
    pub right: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Snapshot {
    pub pair: Pair,
    pub active: bool,
    pub epoch: u16,
}

fn checked_total(a: u128, b: u64) -> u128 {
    a.checked_add(b as u128).expect("overflow")
}
fn pair_total(p: Pair) -> u128 {
    checked_total(p.left, p.right)
}
pub fn guarded_total(p: Snapshot, limit: u128) -> bool {
    p.active && pair_total(p.pair) <= limit
}
pub fn update_pair(p: Pair, x: u64) -> Pair {
    Pair { right: p.right.saturating_sub(x), left: checked_total(p.left, x) }
}
pub fn snapshot_with_epoch(s: Snapshot, step: u16) -> Snapshot {
    Snapshot {
        pair: s.pair,
        active: s.active,
        epoch: s.epoch.saturating_add(step),
    }
}
fn split_value(a: u128, b: u128) -> (u128, u128) {
    assert!(b != 0);
    (a / b, a % b)
}
pub fn combine_split(a: u128, b: u128) -> u128 {
    let (q, r) = split_value(a, b);
    q.checked_add(r).expect("overflow")
}
pub fn eager_call(a: u64, b: u64) -> bool {
    accept_second(a.checked_add(b).expect("overflow"), false)
}
fn accept_second(_a: u64, flag: bool) -> bool {
    flag
}
pub fn small_product(a: u8, b: u8) -> u8 {
    a.checked_mul(b).unwrap_or(u8::MAX)
}
pub fn bool_code(flag: bool) -> u16 { flag as u16 }
pub fn low_byte(value: u128) -> u8 { value as u8 }
pub fn choose_record(a: Pair, b: Pair, take_a: bool) -> Pair {
    if take_a { a } else { b }
}

pub fn checked_record_total(p: Pair) -> Option<u128> {
    p.left.checked_add(p.right as u128)
}
pub fn optional_increment(p: Pair, extra: u128) -> Option<u128> {
    let total = checked_record_total(p)?;
    total.checked_add(extra)
}
pub fn optional_tuple(a: u128, b: u128) -> Option<(u128, u128)> {
    if b == 0 { return None; }
    Some((a / b, a % b))
}
pub fn unpack_optional(a: u128, b: u128) -> Option<u128> {
    let (q, r) = optional_tuple(a, b)?;
    Some(q.saturating_add(r))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Direction { Forward, Reverse, Stop }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FixtureError { Overflow, NotActive }

pub fn transition_direction(d: Direction) -> Direction {
    match d {
        Direction::Forward => Direction::Reverse,
        Direction::Reverse => Direction::Stop,
        Direction::Stop => Direction::Forward,
    }
}
fn require_active(d: Direction) -> Result<(), FixtureError> {
    if d == Direction::Stop { return Err(FixtureError::NotActive); }
    Ok(())
}
pub fn adjusted_snapshot(s: Snapshot, d: Direction, extra: u128) -> Result<Pair, FixtureError> {
    require_active(d)?;
    let left = s.pair.left.checked_add(extra).ok_or(FixtureError::Overflow)?;
    Ok(Pair { left, right: s.pair.right })
}

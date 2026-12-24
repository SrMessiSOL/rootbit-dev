// Original generic value-state tests, unrelated to protocol data.
#[derive(Clone, Copy)]
struct Ledger {
    balances: [u64; 4],
    epoch: u64,
}
impl Ledger {
    fn balance(&self, index: usize) -> u64 {
        self.balances[index]
    }
    fn with_balance(mut self, index: usize, value: u64) -> Self {
        self.balances[index] = value;
        self
    }
    fn bump(mut self, delta: u64) -> Self {
        self.epoch = self.epoch + delta;
        self
    }
}
fn method_transition(state: Ledger, index: usize, value: u64, epoch: u64) -> (Ledger, u64) {
    let before = state.balance(index);
    let next = state.with_balance(index, value).bump(epoch);
    (next, before)
}
fn array_fold(xs: [u64; 4], initial: u64) -> u64 {
    let mut total = initial;
    for i in 0usize..4 {
        total = total.saturating_add(xs[i]);
    }
    total
}
fn copy_before_write(xs: [u64; 4], index: usize, value: u64) -> ([u64; 4], [u64; 4]) {
    let mut next = xs;
    let before = next;
    next[index] = value;
    (before, next)
}
fn shift_bits(value: u64, shift: u64) -> (u64, u64) {
    (value << shift, value >> shift)
}
fn bounded_while(xs: [u64; 4], needle: u64) -> bool {
    let mut i: usize = 0;
    while i < 4 {
        if xs[i] == needle {
            return true;
        }
        i += 1;
    }
    false
}
fn branch_mutation(value: u64, flag: bool, delta: u64) -> u64 {
    let mut n = value;
    if flag {
        n = n.saturating_add(delta);
    } else {
        n = n.saturating_sub(delta);
    }
    n
}

// Optional independently compiled oracle against the pinned source.
// This binary does not implement arithmetic: it calls the upstream Rust
// helpers directly. Compile only with the reviewed, hash-pinned source.
#![allow(dead_code, unexpected_cfgs)]
mod wide_math {
    include!(env!("PERCOLATOR_WIDE_MATH"));
}
use std::io::{self, BufRead};
use wide_math::{
    U256, checked_mul_div_ceil_u256, mul_div_floor_u256_with_rem,
    floor_div_signed_conservative_i128, wide_mul_div_floor_u128,
    mul_div_floor_u128, mul_div_ceil_u128, wide_signed_mul_div_floor_from_k_pair,
};

fn wide(words: &[u64]) -> U256 {
    assert_eq!(words.len(), 4);
    U256::new(words[0] as u128 | ((words[1] as u128) << 64),
              words[2] as u128 | ((words[3] as u128) << 64))
}
fn limbs(x: U256) -> [u64; 4] {
    [x.lo() as u64, (x.lo() >> 64) as u64,
     x.hi() as u64, (x.hi() >> 64) as u64]
}
fn print128(x: u128) {
    println!("ok {} {}", x as u64, (x >> 64) as u64);
}
fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.expect("read oracle input");
        let mut tokens = line.split_whitespace();
        let op = tokens.next().expect("operation");
        let fields: Vec<u64> = tokens.map(|s| s.parse::<u64>().expect("u64")).collect();
        assert_eq!(fields.len(), 12);
        let a = wide(&fields[0..4]);
        let b = wide(&fields[4..8]);
        let d = wide(&fields[8..12]);
        match op {
            // Only accepted floor vectors are sent; the upstream reference
            // helper's panic behavior is not a stable Rootbit error ABI.
            "floor" => {
                let (q, r) = mul_div_floor_u256_with_rem(a, b, d);
                print!("ok");
                for word in limbs(q).into_iter().chain(limbs(r)) { print!(" {}", word); }
                println!();
            }
            "ceil" => match checked_mul_div_ceil_u256(a, b, d) {
                Some(q) => {
                    print!("ok");
                    for word in limbs(q) { print!(" {}", word); }
                    println!();
                }
                None => println!("none"),
            },
            // Strict common mathematical domains selected by the Python
            // caller. No panic behavior or production error ABI is asserted.
            "native_floor" => print128(mul_div_floor_u128(a.lo(), b.lo(), d.lo())),
            "native_ceil" => print128(mul_div_ceil_u128(a.lo(), b.lo(), d.lo())),
            "wide_floor128" => print128(wide_mul_div_floor_u128(a.lo(), b.lo(), d.lo())),
            "signed_floor128" => print128(floor_div_signed_conservative_i128(a.lo() as i128, d.lo()) as u128),
            "k_pair128" => print128(wide_signed_mul_div_floor_from_k_pair(a.lo(), b.lo() as i128, b.hi() as i128, d.lo()) as u128),
            _ => panic!("unknown arithmetic operation"),
        }
    }
}

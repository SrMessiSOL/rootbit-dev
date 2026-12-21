"""Independent status specifications and executable state comparisons for #18."""
import random
import unittest

import z3 as z
from rb import adaptive, branches, dev, ir
from rb.compiler import Compiler
from rb.language import Program
from rb.sbpf import Assembler

PROFILES = ('default', 'compact', 'fused', 'range')


def build(source, mode):
    c = Compiler(Program(ir.encode(source)))
    c.compact_errors = mode != 'default'
    if mode in ('fused', 'range'):
        c.fused = c.compact_wide = c.precision = c.tuned = True
        c.live_alloc = c.paired = c.adaptive = c.global_alloc = True
        c.range_opt = mode == 'range'
    return c, c.build()[0]


ALLOCATION = """program allocation
input units:u64 floor:u64
account book mut owned weight:u64 supply:u64
var weight = book.weight
let total = book.supply + units
let share = narrow(weight * units / total)
require share >= floor else 431
book.weight = weight - share
accept
"""


class ExplicitErrors(unittest.TestCase):
    def test_symbolic_targets(self):
        for code in (1, 16, 431, 2147483647):
            block = Assembler()
            block.check('==', 4, 0, code)
            self.assertEqual(next(adaptive.slots(block, 0, 1))[3], f'error_{code}')
            self.assertTrue(adaptive.dead(block, 0, {5}))
            self.assertFalse(adaptive.dead(block, 0, {4}))

    def test_dispatch_declines_custom_default(self):
        block = Assembler()
        block.check('>', 4, 6, 431)
        block.emit(0x95)
        self.assertFalse(adaptive.switch(block, 0, 0))

    def test_guard_order_all_u64(self):
        source = """program limits
input amount:u64 minimum:u64
account ledger mut owned balance:u64
require amount >= minimum else 431
require amount <= ledger.balance else 702
ledger.balance = ledger.balance - amount
accept
"""
        def spec(env):
            amount = env['amount']
            return z.If(z.ULT(amount, env['minimum']), branches.word(431),
                        z.If(z.UGT(amount, env['ledger.balance']), branches.word(702),
                             branches.word(0)))
        for mode in PROFILES:
            c, elf = build(source, mode)
            self.assertEqual(branches.prove_status(c.p, elf, spec)['status'], 'proved')
            self.assertEqual(branches.validate(c.p, elf)['status'], 'proved')
        _, wrong = build(source.replace('431', '432'), 'range')
        with self.assertRaisesRegex(ValueError, 'counterexample'):
            branches.prove_status(c.p, wrong, spec)

    def test_ratio_differential(self):
        rng = random.Random(180431)
        top = 2**64-1
        cases = [(0, 1, 0), (top, 0, top), (top, top-1, 1), (51, 2, 3)]
        cases += [(rng.getrandbits(64), rng.getrandbits(63), rng.getrandbits(63))
                  for _ in range(128)]
        for mode in PROFILES:
            c, elf = build(ALLOCATION, mode)
            for weight, supply, units in cases:
                share = weight*units//(supply+units)
                for floor in (share, min(top, share+1)):
                    status = 431 if floor > share else 0
                    result = dev.simulate(c, elf, dict(inputs=dict(units=units, floor=floor),
                        accounts={'book':dict(weight=weight, supply=supply)}, status=status))
                    self.assertEqual(result['state'], {'book.weight':weight if status else weight-share,
                                                       'book.supply':supply})

    def test_fee_swap(self):
        # Independent constant-product fixture with a 1% fee and two guards.
        source = """program exchange
input deposit:u64 limit:u64
account reserves mut owned left:u64 right:u64
let after_fee = deposit - deposit / 100
let payout = narrow(after_fee * reserves.right / (reserves.left + after_fee))
require payout != 0 else 913
require payout >= limit else 914
reserves.right = reserves.right - payout
reserves.left = reserves.left + deposit
accept
"""
        rng = random.Random(918)
        cases = [(1, 1, 0), (2, 5, 100), (3, 1 << 63, 1 << 60)]
        cases += [(rng.randrange(1, 2**62), rng.getrandbits(64), rng.getrandbits(62))
                  for _ in range(100)]
        for mode in PROFILES:
            c, elf = build(source, mode)
            for left, right, deposit in cases:
                net = deposit - deposit//100
                payout = right*net//(left+net)
                for limit in (payout, payout+1):
                    expected = 913 if payout == 0 else 914 if payout < limit else 0
                    result = dev.simulate(c, elf, dict(inputs=dict(deposit=deposit, limit=limit),
                        accounts={'reserves':dict(left=left, right=right)}, status=expected))
                    self.assertEqual(result['state'], {
                        'reserves.left': left if expected else left+deposit,
                        'reserves.right': right if expected else right-payout})

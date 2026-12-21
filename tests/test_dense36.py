from pathlib import Path
import unittest
from rb import ir
from rb.compiler import Compiler
from rb.language import Program
from compare.proof36 import validate


def build(inline, dense):
    c = Compiler(Program(ir.encode(Path('compare/full.root').read_text())))
    c.fused = c.compact_wide = c.precision = c.tuned = c.global_alloc = True
    c.adaptive = c.paired = c.live_alloc = c.compact_errors = c.range_opt = True
    c.inline_power, c.dense = inline, dense
    return c.build()[0]


class Profiles(unittest.TestCase):
    def test_rewrites(self):
        base = build(False, False)
        speed = build(True, False)
        dense = build(True, True)
        self.assertLess(len(dense), len(speed))
        self.assertLess(len(speed), len(base))
        for binary, compact in ((speed, False), (dense, True)):
            validate(base, binary, compact)
            for pos in (120, -8, -8*80):
                changed = bytearray(binary)
                changed[pos] ^= 1
                with self.assertRaises(ValueError):
                    validate(base, changed, compact)

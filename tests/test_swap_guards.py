import unittest
from unittest.mock import patch
import z3 as z
from rb.checked36 import check_swap_guards


class SwapGuards(unittest.TestCase):
    def test_reordered(self):
        a, b, c = z.Bools('a b c')
        for first, second in [(a,b),(b,a)]:
            original = z.And(z.Or(first, second), c)
            candidate = z.Or(second, first)
            check_swap_guards(original, candidate, {c})
            with self.assertRaises(ValueError):
                check_swap_guards(original, candidate, set())

    def test_reject_changes(self):
        x, y = z.BitVecs('x y', 64)
        for mutant in (z.ULT(x,y), z.ULE(y,x), z.Not(z.ULE(x,y))):
            with self.assertRaises(ValueError):
                check_swap_guards(z.ULE(x,y), mutant, set())

    def test_unknown_is_not_a_proof(self):
        a,b = z.Bools('a b')
        with patch('rb.checked36.proof35.discharge', return_value=z.unknown):
            with self.assertRaises(ValueError):
                check_swap_guards(z.Or(a,b), z.Or(b,a), set())

    def test_grouped_and_split(self):
        a, b, c = z.Bools('a b c')
        grouped = z.And(a, z.Not(z.Or(z.Not(b), z.Not(c))))
        split = z.And(z.And(a,b), c)
        check_swap_guards(grouped, split, set())
        check_swap_guards(split, grouped, set())
        with self.assertRaises(ValueError):
            check_swap_guards(grouped, z.And(a,b), set())
        with self.assertRaises(ValueError):
            check_swap_guards(a, z.And(a,b), {b})

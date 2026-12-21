"""Clean-room behavioral checks for typed calls inside larger expressions."""
import unittest

from rb import branches, dev, ir
from rb.compiler import Compiler
from rb.features import call_expression
from rb.language import Program

HEADER = """program parcels
input units:u64 divisor:u64
account box mut owned count:u64
fn inc<T>(n:T) -> T
    return n + 1
end
fn combine(a,b)
    return a + b
end
"""


def compile_expr(expr):
    c = Compiler(Program(ir.encode(HEADER + 'box.count = ' + expr + '\naccept\n')))
    return c, c.build()[0]


class TypedExpressions(unittest.TestCase):
    def run_case(self, expr, units, divisor, status, value):
        c, elf = compile_expr(expr)
        dev.simulate(c, elf, dict(inputs=dict(units=units, divisor=divisor),
            accounts={'box':{'count':17}}, status=status, expect={'box.count':value}))

    def test_separate_widths(self):
        expr = 'combine(inc<u8>(units), inc<u64>(divisor))'
        self.run_case(expr, 254, 400, 0, 656)
        self.run_case(expr, 255, 400, 13, 17)
        self.run_case(expr, 256, 0, 13, 17)
        c, elf = compile_expr(expr)
        self.assertEqual(branches.validate(c.p, elf)['status'], 'proved')

    def test_nested_and_ordered(self):
        self.run_case('2 * inc<u64>(inc<u8>(units))', 254, 0, 0, 512)
        self.run_case('combine(units / divisor, inc<u8>(units))', 256, 0, 11, 17)
        self.run_case('combine(inc<u8>(units), units / divisor)', 256, 0, 13, 17)

    def test_annotations_are_local(self):
        expr = '"é inc<u8>(x)" == inc<u64>(x)'
        tree, widths = call_expression(expr, {'inc'})
        self.assertEqual(widths, {tree.comparators[0].func.col_offset:'u64'})
        self.assertFalse(call_expression('inc < n > (units)', {'inc'})[1])
        self.assertFalse(call_expression('inc_suffix<u8>(units)', {'inc'})[1])

    def test_invalid_width_and_arity(self):
        for expr in ('1 + inc<u32>(units)', 'inc<u8>(inc(units))',
                     '1 + combine<u8>(units, divisor)', 'inc<u64>(inc<u8>())'):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                compile_expr(expr)

    def test_typed_guards_and_conditions(self):
        source = HEADER + """require inc<u64>(units) >= divisor else 811
if inc<u8>(units) > divisor
box.count = inc<u64>(units)
else
box.count = 0
end
accept
"""
        c = Compiler(Program(ir.encode(source)))
        elf = c.build()[0]
        for units, divisor, status, value in [(6,7,0,0),(7,7,0,8),(255,257,811,17),(255,256,13,17)]:
            dev.simulate(c, elf, dict(inputs=dict(units=units, divisor=divisor),
                accounts={'box':{'count':17}}, status=status, expect={'box.count':value}))

"""The product of high limbs needs a guard only when both can be nonzero."""
import unittest
from rb.wide import lower
from rb import dev, ir
from rb.compiler import Compiler
from rb.language import Program


class ProductGuard(unittest.TestCase):
    def test_all_widths(self):
        for a in ('u64','u128'):
            for b in ('u64','u128'):
                with self.subTest(a=a,b=b):
                    text = f"""program product
input left:{a} right:{b}
account state mut owned value:u128
state.value = left * right
accept"""
                    guards = [s for s in lower(text).splitlines() if s.startswith('require ')]
                    self.assertEqual(len(guards), int(a == b == 'u128'))
                    compiler = Compiler(Program(ir.encode(text)))
                    binary, _ = compiler.build()
                    def fields(name, kind):
                        if kind == 'u64':
                            return {name: 1}
                        return {name+'__rb17lo': 0, name+'__rb17hi': 1}
                    over = a == b == 'u128'
                    dev.simulate(compiler, binary, dict(
                        inputs=fields('left',a) | fields('right',b),
                        accounts=dict(state=dict(value__rb17lo=0,value__rb17hi=0)),
                        status=13 if over else 0,
                        expect={'state.value__rb17lo': int(a == b == 'u64'),
                                'state.value__rb17hi': int(a != b)}))

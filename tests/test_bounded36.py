import random
import unittest

from rb import ir
from rb.compiler import Compiler
from rb.dev import simulate
from rb.language import Program
from rb.bounded import certificate


def compile_price(scale,offset,lo,hi,reverse=False):
    denominator=f'{offset}+quantity' if reverse else f'quantity+{offset}'
    source=f"""program price
input quantity:u64
account out mut owned price:u64
require quantity >= {lo}
require quantity <= {hi}
out.price = muldiv_strict(quantity,{scale},{denominator})
accept
"""
    compiler=Compiler(Program(ir.encode(source)))
    compiler.bounded_ratios=True
    compiler.compact_errors=True
    binary,asm=compiler.build()
    return compiler,binary,asm


class BoundedPrice(unittest.TestCase):
    def test_general_bounds(self):
        rng=random.Random(3617)
        for s,d,hi in [(71,3,1000),(10**12,10**8,10**10),
                       (1073000000000000,30000000000,100000000000)]:
            for reverse in (True,False):
                c,binary,asm=compile_price(s,d,1,hi,reverse)
                self.assertNotIn('local ratio',asm)
                for x in [1,hi,hi-1]+[rng.randint(1,hi) for _ in range(100)]:
                    simulate(c,binary,dict(inputs={'quantity':x},accounts={'out':{'price':0}},
                        status=0,expect={'out.price':(x*s-1)//(x+d)}))

    def test_fallback(self):
        for s,d,lo,hi in [(1,3,0,50),(2**62,2**55,1,2**55),(2,4,1,2**64-1)]:
            self.assertIsNone(certificate(lo,hi,s,d))
            _,_,asm=compile_price(s,d,lo,hi)
            self.assertIn('local ratio',asm)

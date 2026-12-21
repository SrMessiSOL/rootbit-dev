"""Differential tests for nested, fallible function arguments."""
import random
import unittest
from rb import ir, dev
from rb.compiler import Compiler
from rb.language import Program

PROGRAM = """program sequence
input a:u64 b:u64 factor:u64 first:u64 second:u64 enabled:u64
account out mut owned result:u64
fn leftvalue(x,flag)
    require flag == 0 else 6001
    return x
end
fn rightvalue(x,flag)
    require flag == 0 else 6002
    return x
end
fn combine(x,y)
    return x + y
end
if enabled == 1
"""
NESTED = "out.result = combine(leftvalue(a,first),rightvalue(b,second)) * factor"
FLAT = """let one = leftvalue(a,first)
let two = rightvalue(b,second)
let total = combine(one,two)
out.result = total * factor"""
CASES = [(0, 0, 1, 0, 0, 0, 0), (1, 2, 3, 0, 6002, 6002, 17), (1, 2, 3, 6001, 6002, 6001, 17), (2, 3, 4, 0, 0, 0, 20), (3, 5, 0, 0, 0, 0, 0)]
INITIAL = 17


class NestedContract(unittest.TestCase):
    def test_order_and_state(self):
        rng = random.Random(10037)
        extra = []
        for _ in range(128):
            a, b, k = (rng.getrandbits(20) for _ in range(3))
            x, y = rng.choice([0, 6001]), rng.choice([0, 6002])
            extra.append((a,b,k,x,y,x or y,INITIAL if x or y else (a+b)*k))
        overflow = [(2**64-1,1,1,0,0,11,INITIAL), (2**63,0,2,0,0,11,INITIAL)]
        for opt in (False, True):
            for expr in (NESTED, FLAT):
                program = Program(ir.encode(PROGRAM + expr + "\nend\naccept\n"))
                compiler = Compiler(program, opt)
                image = compiler.build()[0]
                for a,b,k,x,y,status,value in CASES + extra + overflow:
                    for enabled in (0,1):
                        case = dict(inputs=dict(a=a,b=b,factor=k,first=x,second=y,enabled=enabled),
                                    accounts={'out': {'result': INITIAL}},
                                    status=status if enabled else 0)
                        got = dev.simulate(compiler, image, case)
                        self.assertEqual(got['state']['out.result'], value if enabled else INITIAL)

    def test_identical_lowering(self):
        for opt in (False, True):
            images = []
            for expr in (NESTED, FLAT):
                p = Program(ir.encode(PROGRAM + expr + "\nend\naccept\n"))
                images.append(Compiler(p, opt).build()[0])
            self.assertTrue(images[0] == images[1], (opt, len(images[0]), len(images[1])))

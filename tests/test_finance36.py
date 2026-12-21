import hashlib
import json
from pathlib import Path
import unittest
from rb import ir
from rb.compiler import Compiler
from rb.dev import simulate
from rb.financecheck import validate
from rb.language import Program


def build(finance):
    compiler=Compiler(Program(ir.encode(Path('compare/full.root').read_text())))
    compiler.fused=compiler.compact_wide=compiler.precision=compiler.tuned=True
    compiler.global_alloc=compiler.adaptive=compiler.live_alloc=compiler.paired=True
    compiler.compact_errors=compiler.range_opt=compiler.inline_power=True
    compiler.finance_opt=finance
    return compiler,compiler.build()[0]


class Specialization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference=build(False)
        cls.optimized=build(True)

    def test_frozen_elf(self):
        compiler,binary=self.optimized
        plan=json.loads(Path('compare/plan36.json').read_text())
        self.assertEqual(hashlib.sha256(binary).hexdigest(),plan['elf'])
        self.assertEqual(len(compiler.finance_checks),6)
        self.assertLess(len(binary),8000)

    def test_mutations(self):
        for pc in (29,189,195,204,640,674,684,709,860):
            with self.subTest(pc=pc),self.assertRaises(ValueError):
                changed=bytearray(self.optimized[1])
                changed[120+pc*8+4]^=1
                validate(self.reference[1],changed)

    def compare(self,values,status):
        data=dict(zip('a b c d e f g h i'.split(),[0]*9))
        data.update(dict(zip(('op',*data),values)))
        account=dict.fromkeys(('status','p','q','r','s','t'),2**64-1)
        case=dict(inputs=data,accounts={'out':account},status=status)
        states=[simulate(c,binary,case)['state'] for c,binary in (self.reference,self.optimized)]
        self.assertEqual(*states)

    def test_liquidity(self):
        self.compare([5,0,3877754527946,0,77100344183100,65183331652467,1],0)
        self.compare([5,10,0,3,0,4,13],0)
        self.compare([5,10,0,3,0,4,14],1)
        self.compare([5,2**64-1,1,1,1,2,0],1)
        self.compare([5,0,0,0,0,1,0],1)

    def test_limits(self):
        for k in (0,15,2**64-1):
            self.compare([k],1)
        for amount in (10000000,10000001,10000019,10000020,91492610144):
            self.compare([7,2**64-1,amount],0)
            self.compare([7,amount,91492610144],0)
        self.compare([7,10000000,91492610145],1)

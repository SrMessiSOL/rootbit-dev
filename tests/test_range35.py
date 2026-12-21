import struct
import unittest
from pathlib import Path

from compare.status35 import check_order
from rb import ir
from rb.compiler import Compiler
from rb.language import Program
from rb.pairproof import certify


class RangeBuild(unittest.TestCase):
    def test_precedence_witness(self):
        with self.assertRaisesRegex(ValueError, 'counterexample'):
            check_order('x / y + valid(x)', False, True)

    def test_both_modes(self):
        for compact in (True, False):
            for first,expr in [(False,'x / y + valid(x)'),(True,'valid(x) + x / y')]:
                self.assertEqual(check_order(expr,compact,first)['status'],'proved')

    def test_scaled_pair_rejects_modified_multiplier(self):
        program=Program(ir.encode(Path('compare/full.root').read_text()))
        c=Compiler(program)
        c.range_opt=c.fused=c.compact_wide=c.precision=c.tuned=True
        c.global_alloc=c.adaptive=c.paired=c.live_alloc=c.compact_errors=True
        elf=c.build()[0]
        code=list(struct.iter_unpack('<BBhi',elf[120:]))
        start=certify(code)
        self.assertEqual(code[start+46],(183,2,0,-1))
        code[start+47]=(63,18,0,0)
        with self.assertRaises(ValueError):
            certify(code)

    def test_differential_guards_do_not_alias(self):
        import z3 as z
        from compare.differential35 import equivalent
        x, y = z.BitVecs('x y',64)
        self.assertTrue(equivalent([z.ULT(x,y)], [z.Not(z.UGE(x,y))]))
        self.assertFalse(equivalent([z.ULT(x,y)], [z.ULE(x,y)]))

    def test_vault_rejects_changed_error_code(self):
        from compare.differential35 import build, vault
        program = Program(ir.encode(Path('compare/full.root').read_text()))
        binary, targets = build(program, True)
        self.assertEqual(vault(program, (binary,targets)), 7)
        code = bytearray(binary)
        fail = binary.index(struct.pack('<BBhiBBhi',183,0,0,1,149,0,0,0),120)
        code[fail+4] = 2
        with self.assertRaisesRegex(ValueError, 'vault status'):
            vault(program, (bytes(code),targets))


class RangeArithmetic(unittest.TestCase):
    @staticmethod
    def compile(source, inline_power=False):
        compiler = Compiler(Program(ir.encode(source)))
        compiler.fused = compiler.compact_wide = compiler.precision = compiler.tuned = True
        compiler.global_alloc = compiler.adaptive = compiler.live_alloc = compiler.paired = True
        compiler.compact_errors = compiler.range_opt = True
        compiler.inline_power = inline_power
        return compiler, compiler.build()[0]

    def test_inline_square_and_early_exit(self):
        for inline in (False, True):
            with self.subTest(inline_power=inline):
                self.check_power(inline)

    def check_power(self, inline):
        from rb.dev import simulate
        c, elf = self.compile("""program power_demo
input x:u64 n:u64
account out mut owned value:u64
out.value = pow_scaled(x,n)
accept
""", inline_power=inline)
        scale = 10**18
        for base in (0,1,10**9-1,10**9,scale//2,scale-1,scale):
            for exponent in (0,1,2,3,16,32768,65535):
                x,n,result = base,exponent,scale
                while n:
                    if n & 1:
                        result = result*x//scale
                    x = x*x//scale
                    n >>= 1
                simulate(c,elf,dict(inputs=dict(x=base,n=exponent),accounts={'out':{'value':0}},
                                    status=0,expect={'out.value':result}))

    def test_ratio_modes_and_zero_divisor(self):
        from rb.dev import simulate
        top = (1<<64)-1
        for fn in ('muldiv','muldiv_up','muldiv_strict'):
            c, elf = self.compile(f"""program ratio_demo
input a:u64 b:u64 d:u64
account out mut owned value:u64
out.value = {fn}(a,b,d)
accept
""")
            for a,b in ((0,0),(1,1),(top,top),(top,1<<32),(top-1,top//2)):
                for d in (0,1,(1<<32)-1,1<<32,1<<63,top):
                    v = a*b + {'muldiv':0,'muldiv_up':d-1,'muldiv_strict':-1}[fn]
                    valid = d != 0 and 0 <= v//d <= top
                    simulate(c,elf,dict(inputs=dict(a=a,b=b,d=d),accounts={'out':{'value':7}},
                                        status=0 if valid else 1,expect={'out.value':v//d if valid else 7}))

    def test_reject_modified_inline_square(self):
        from rb.helperproof import prove
        c, elf = self.compile(Path('compare/full.root').read_text())
        bad = bytearray(elf)
        bad[120+8*(c.labels['power']+21)+4] ^= 1
        with self.assertRaisesRegex(ValueError,'unexpected square'):
            prove(bytes(bad),c.labels['ratio'],c.labels['power'])

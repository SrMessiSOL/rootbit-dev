import unittest
from rb.compiler import Compiler
from rb.language import Program
from rb.ir import encode


def compile_query(flag, query):
    c = Compiler(Program(encode(f'program q\naccount s {flag}\nrequire {query} == 0\naccept')))
    c.build()
    return c


class TokenReaders(unittest.TestCase):
    def test_full_tags(self):
        for flag in ('token','token2022'):
            for field,offset in [('delegate_option',72),('close_authority_option',129)]:
                c = compile_query(flag,'s.'+field)
                self.assertEqual(c.p.accounts['s'].fields[field],(88+offset,'u32'))
                self.assertIn(88+offset,[i[3] for i in c.insns if i[0]==0x61])

    def test_explicit_compat(self):
        for name,extra in [('has_extension',''),('extension_u8',', 0'),('extension_u64',', 0')]:
            def code(suffix):
                c = compile_query('token2022',f'{name}{suffix}(s, TransferFeeAmount{extra})')
                self.assertTrue(c.repeat_bounds)
                return [x[0] for x in c.insns]
            strict,compat = code(''),code('_compat')
            self.assertEqual(len(strict),len(compat)+1)
            with self.assertRaises(ValueError):
                compile_query('token',f'{name}_compat(s, TransferFeeAmount{extra})')

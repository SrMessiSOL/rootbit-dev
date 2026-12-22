"""Independent entry equivalence cases for the accelerated PDA layout."""
import unittest
from rb import ir
from rb.language import Program
from rb.compiler import Compiler
from rb.equiv import validate


class PdaDescriptors(unittest.TestCase):
    def test_descriptor_counts_and_calls(self):
        for literal in ('a','12345678'):
            for keys in ('actor.key','actor.key, peer.key','peer.key, actor.key','actor.key, actor.key'):
                with self.subTest(literal=literal,keys=keys):
                    blob=ir.encode(f"""program bookkey
input amount:u64
account actor signer
account peer signer
account book mut owned value:u64
pda book = ["{literal}", {keys}]
book.value = 1
accept""")
                    c=Compiler(Program(blob))
                    image,_=c.build()
                    self.assertTrue(validate(blob,c,image)['includes_entry'])
                    n=keys.count(',')+2
                    start,count,bump=c.signed['book']
                    self.assertEqual((count,bump),(n+1,start-8))
                    calls=0
                    descriptors=0
                    for pc,(op,d,s,off,k,text) in enumerate(c.insns):
                        if 'call sol_' in text:
                            calls+=1
                        elif op==0x7a and d==10 and start<=off<start+16*(n+3):
                            descriptors+=1
                        else:
                            continue
                        bad=bytearray(image)
                        bad[124+8*pc]^=1
                        with self.assertRaises(ValueError):
                            validate(blob,c,bytes(bad))
                    self.assertEqual(calls,7)
                    self.assertEqual(descriptors,n+3)

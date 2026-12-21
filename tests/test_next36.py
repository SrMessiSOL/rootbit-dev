import hashlib
import json
from pathlib import Path
import unittest
from rb import checked36,ir
from rb.compiler import Compiler
from rb.dev import simulate
from rb.language import Program


def build(next_profile):
    c=Compiler(Program(ir.encode(Path('compare/full.root').read_text())))
    c.fused=c.compact_wide=c.precision=c.tuned=c.global_alloc=True
    c.adaptive=c.paired=c.live_alloc=c.compact_errors=c.range_opt=True
    c.inline_power=c.finance_opt=True
    c.finance_next=next_profile
    return c,c.build()[0]


class CheckedProfiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=build(False)
        cls.after=build(True)

    def test_replay(self):
        rows=json.loads(Path('compare/next36.json').read_text())
        plan=json.loads(Path('compare/next36-plan.json').read_text())
        digest=hashlib.sha256(self.after[1]).hexdigest()
        self.assertEqual(plan['elf'],digest)
        self.assertEqual(plan['seeds'],[[r['seed'],r['rejection_seed']] for r in rows])
        self.assertEqual(len(rows),2)
        for row in rows:
            stats=row['results']['finance']
            self.assertEqual(stats['elf'],digest)
            self.assertEqual(stats['bytes'],len(self.after[1]))
            self.assertEqual(stats['rejected'],140000)
            self.assertEqual(stats['means'][9],50)

    def test_changed_instructions(self):
        c,binary=self.after
        for pc in (27,199,475,580,900):
            with self.subTest(pc=pc),self.assertRaises((ValueError,KeyError)):
                changed=bytearray(binary)
                offset,mask={199:(1,16),475:(2,8)}.get(pc,(4,1))
                changed[120+8*pc+offset]^=mask
                checked36.validate(c.p,self.before[1],changed)

    def test_zero_and_equal_reserves(self):
        for args in [(5,9,7,0,3,4,1),(5,7,9,3,0,4,1),(5,10,10,7,7,7,1),
                     (5,17,27,4,13,3,1),(1,11136809032,5221655983,200,195658296,24057957)]:
            data=dict.fromkeys(('op',*'abcdefghi'),0)
            data.update(zip(data,args))
            case=dict(inputs=data,accounts={'out':dict.fromkeys(('status',*'pqrst'),2**64-1)},status=0)
            self.assertEqual(*(simulate(c,b,case)['state'] for c,b in (self.before,self.after)))

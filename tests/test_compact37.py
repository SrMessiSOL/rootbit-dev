import hashlib
import unittest

import z3 as z
from compare.trim36_check import build
from rb import dev
from rb.digits37 import lower


class CompactFinance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c,base=build(True,True)
        c.suffix37=c.shared37=c.bounded37=True
        cls.old=lower(c,base)[0]
        c,base=build(True,True)
        c.suffix37=c.shared37=c.bounded37=c.compact37=True
        cls.image=lower(c,base)[0]
        cls.compiler=c

    def compare_case(self,args,status=0):
        data=dict.fromkeys(('op',*'abcdefghi'),0)
        data.update(zip(data,args))
        def run(binary):
            case=dict(inputs=data,accounts={'out':dict.fromkeys(('status',*'pqrst'),2**64-1)},status=status)
            return dev.simulate(self.compiler,binary,case)['state']
        self.assertEqual(run(self.old),run(self.image),args)

    def test_vault_chains(self):
        self.assertEqual(hashlib.sha256(self.image).hexdigest(),
                         'cabe6534142f7912e505b28b8afcb37e331412b02bace5c89748c53ed5b4f4b4')
        m=2**64-1
        for x in (0,1,2**63,m):
            self.compare_case([10,x,x,0,0,m,x,m-x,0])
            self.compare_case([10,x,x,1,0,m,x,m-x,0],1)
            self.compare_case([10,x,x,0,0,m,x,m-x,1],1)

    def test_boundaries(self):
        for d in (1,2**21,2**42-1,2**42):
            self.compare_case([2,d,d,d,2**64-1])
            self.compare_case([2,d,d,d-1,1])
            self.compare_case([5,d,d,d,d,d,0])
        self.compare_case([5,1,1,0,0,1,1],1)
        for exp in (0,1,2,255,65535):
            for rate in (0,1,10000):
                self.compare_case([8,2,890000000,exp,1,rate,0,exp])
        self.compare_case([8,2,890000000,65536,1,0,0,1],1)
        self.compare_case([8,2,890000000,1,1,10001,0,1],1)
        self.compare_case([9,3,1,2,2,5,2])
        self.compare_case([9,3,1,2,2,5,3])
        for v in (2**31,2**32-1,2**32):
            self.compare_case([11,1,1,1,1,v,1],int(v>=2**32))
        self.compare_case([14])
        self.compare_case([15],1)

    def test_range_facts(self):
        k,c,rate=z.Ints('k c rate')
        solver=z.Solver()
        base=(10000-rate)*10**14
        solver.add(k>=0,k<=c,c<=65535,rate>=0,rate<=10000,
                   z.Or(base<0,base>10**18,k>65535))
        self.assertEqual(solver.check(),z.unsat)
        u=z.BitVec('u',64)
        solver=z.Solver()
        solver.add(z.Xor(z.ULE(u,2**32-1),z.ZeroExt(32,z.Extract(31,0,u))==u))
        self.assertEqual(solver.check(),z.unsat)

    def test_liquidity_rounding_paths(self):
        # Cover floor overflow, mixed-width limbs and both ceil consumers.
        m=2**64-1
        for d in (1,2**24,2**32,2**40,2**48-1,2**48,2**63,m-1):
            for a in (1,2**20,2**32,2**60,m):
                self.compare_case([5,a,a,d,d,d+1,0],int(a*(d+1)//d>m))
        self.compare_case([5,m,m,1,1,m,0],1)
        self.compare_case([5,0,10,0,2,2,0])
        self.compare_case([5,10,0,2,0,2,0])

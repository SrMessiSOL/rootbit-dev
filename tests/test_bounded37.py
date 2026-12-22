import hashlib
import unittest
import z3 as z
from compare.trim36_check import build
from rb.digits37 import lower
from rb import dev


class BoundedProfile(unittest.TestCase):
    def test_ranges(self):
        c,k,e,b,x,t,y = z.Reals('c k e price x amount y')
        limit = 2**64-1
        def exclude(*terms):
            solver=z.SolverFor('QF_NRA')
            solver.set(timeout=30000)
            solver.add(*terms)
            self.assertEqual(solver.check(),z.unsat)
        exclude(k>=0,k<=c,e>=0,c*e<=b,b<=890000000,
                z.Or(k*e>b,k*e>limit))
        # The maximum cubic numerator occurs at the inclusive 24-bit caps.
        self.assertLess(890000000+((2**24-1)**3+10**11-1)//10**11,2**64)
        # A floor quotient exceeding u64 would require this inequality.
        exclude(x>0,t>=0,x+t<=limit,y>=0,y<=limit,
                y*t >= (limit+1)*(x+t))
        # Both checked subtraction chains in vault coverage.
        exclude(x>=0,t>=0,y>=0,b>=0,
                z.Xor(z.And(x>=t,x-t>=y,x-t-y>=b),x>=t+y+b))

    def test_fee_edges(self):
        c,base=build(True,True)
        c.suffix37=c.shared37=c.bounded37=True
        image=lower(c,base)[0]
        self.assertEqual(hashlib.sha256(image).hexdigest(),
                         'd3889d9f88d834d3c17ea5a59b0c894c2a3c6f647f4f85f0b5f3fd64791e155f')
        cap=2**24-1
        fields=('status',*'pqrst')
        def charge(a,b,count,rate,f,g,reject=False):
            args=[8,a,b,count,1,rate,f,g,cap,cap]
            case=dict(inputs=dict(zip(('op',*'abcdefghi'),args)),
                      accounts={'out':dict.fromkeys(fields,2**64-1)},status=int(reject))
            state=dev.simulate(c,image,case)['state']
            if not reject:
                k=count if g<f else min(count,g-f)
                price=b if a==0 else b-k*rate
                self.assertEqual(state['out.p'],price)
                self.assertEqual(state['out.q'],(cap**3+10**11-1)//10**11)
                self.assertEqual(state['out.r'],890000000)
        for f,g in [(1,0),(0,0),(0,1),(0,65535),(0,2**64-1)]:
            charge(1,655350,65535,10,f,g)
        charge(1,655350,65535,11,0,0,True)
        charge(1,655350,2,2**63,0,0,True)
        charge(0,890000000,0,0,0,0)
        charge(2,890000000,0,10001,0,0,True)

    def test_withdraw_wide_boundaries(self):
        c,base=build(True,True)
        c.suffix37=c.shared37=c.bounded37=True
        image=lower(c,base)[0]
        fields=('status',*'pqrst')
        maximum=2**64-1
        for d in (2**42,2**48-1,2**48,2**63-1,2**63,2**63+1,maximum):
            for a in (1,d//2,d):
                for b in (0,1,2**32,maximum):
                    p,q=a*b//d,a*maximum//d
                    args=(6,a,b,maximum,d,p,q,0,0,0)
                    case=dict(inputs=dict(zip(('op',*'abcdefghi'),args)),
                              accounts={'out':dict.fromkeys(fields,maximum)},status=0)
                    state=dev.simulate(c,image,case)['state']
                    self.assertEqual([state['out.'+k] for k in fields],[1,p,q,0,0,0])

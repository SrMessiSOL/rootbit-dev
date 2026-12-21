"""Independent first-principles oracles for the optional radix path."""
import random
import unittest
from rb import ir,dev
from rb.compiler import Compiler
from rb.language import Program


class Digits37(unittest.TestCase):
    def test_quotient(self):
        rng=random.Random(37012)
        for kind in ('muldiv','muldiv_up','muldiv_strict'):
            text=f"""program price
input x:u64 y:u64 d:u64
account state mut owned v:u64
state.v = {kind}(x,y,d)
accept
"""
            c=Compiler(Program(ir.encode(text)))
            c.digits37=True
            image=c.build()[0]
            self.assertTrue(any('>>= 48' in ins[-1] for ins in c.insns))
            for i in range(512):
                d=rng.choice([0,1,2**32-1,2**32,2**48-1,2**48,2**64-1,rng.getrandbits(47)])
                x=rng.getrandbits(rng.choice([32,46,64]))
                y=rng.getrandbits(rng.choice([46,48,64]))
                n=x*y+{'muldiv':0,'muldiv_up':d-1,'muldiv_strict':-1}[kind]
                case=dict(inputs=dict(x=x,y=y,d=d),accounts={'state':dict(v=0)})
                if d and 0<=n//d<2**64:
                    self.assertEqual(dev.simulate(c,image,case)['state']['state.v'],n//d)
                else:
                    with self.assertRaisesRegex(ValueError,'expected 0, got [1-9]'):
                        dev.simulate(c,image,case)

    def test_division_obligations(self):
        import z3 as z
        # Local digit invariants imply the full quotient by induction.
        hi,lo,d,r,t,q,h,k=z.Ints('high low divisor remainder digit quotient head digitq')
        b=2**16
        def prove(*facts):
            s=z.Solver()
            s.set(timeout=10000)
            s.add(*facts)
            self.assertEqual(s.check(),z.unsat)
        prove(hi>=0,hi<2**32,lo>=0,lo<2**32,hi*2**32+lo>=2**64)
        prove(r>=0,r<d,d<2**48,t>=0,t<b,r*b+t>=2**64)
        prove(r>=0,r<d,t>=0,t<b,k>=b,k*d<=r*b+t)
        prove(h==q*d+r,r*b+t==k*d+lo,h*b+t!=(q*b+k)*d+lo)
        prove(hi<d,lo<2**64,hi*2**64+lo>=d*2**64)
        prove(hi>=d,lo>=0,hi*2**64+lo<d*2**64)

    def test_compact_rejections(self):
        from compare.trim36_check import build
        from rb.digits37 import lower
        c,image=build(True,True)
        bad=bytearray(image)
        bad[-1]^=1
        with self.assertRaises(ValueError):
            lower(c,bytes(bad))
        from copy import copy
        m=2**64-1
        rng=random.Random(3726)
        for flag in (False,True):
            target=copy(c)
            target.zero_entry37=flag
            binary=lower(target,image)[0]
            for den in [0,1,2**42-1,2**42,2**48-1,2**48,2**63-1,2**63,m]+[rng.getrandbits(64) for _ in range(64)]:
                for a in (0,den,min(m,den+1),rng.randint(0,den)):
                    x=rng.getrandbits(64)
                    y=rng.randint(0,den)
                    p=a*x//max(1,den)
                    for op,args,valid,q in [
                        (2,[a,den,y,x],den and a<=den,a*(den-y)//max(1,den)),
                        (6,[a,x,y,den,0,0],0<a<=den,a*y//max(1,den)),
                        (6,[a,x,y,den,min(m,p+1),0],0<a<=den and p==m,0)]:
                        case=dict(inputs=dict(zip(('op',*'abcdefghi'),[op,*args]+[0]*9)),
                                  accounts={'out':dict.fromkeys(('status',*'pqrst'),123)},status=0 if valid else 1)
                        state=dev.simulate(target,binary,case)['state']
                        if valid:
                            self.assertEqual((state['out.p'],state['out.q']),(p,q))

    def test_scaled_ratio(self):
        import z3 as z
        a,d,k,x,n,q,r,t,l,f=z.Ints('a d k x n q r t l f')
        m=2**64-1
        b=2**21
        for facts in [
            [0<=a,a<=d,k>=1,d*k<=m,a*k>m],
            [0<=a,a<=d,d>0,x<=m,a*x>=d*(m+1)],
            [n==q*d+r,r>=0,r<d,k>=1,z.Or(n*k!=q*(d*k)+r*k,r*k<0,r*k>=d*k)],
            [r<d,d<2**42,l>=0,l<b,f<d,r*b+l*f>=2**64],
            [t*f==q*d+r,(t*b+l)*f!=(q*b)*d+r*b+l*f]]:
            s=z.Solver()
            s.set(timeout=10000)
            s.add(*facts)
            self.assertEqual(s.check(),z.unsat)

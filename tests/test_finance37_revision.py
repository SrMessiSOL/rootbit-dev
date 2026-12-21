"""Independent boundary checks for the normalized wide path."""
import unittest
from compare.trim36_check import build
from compare.paired37 import prove
from rb import dev
from rb.digits37 import lower

class FinanceRevision(unittest.TestCase):
    def test_arithmetic_cuts(self):
        self.assertEqual(prove(),14)

    def test_large_deposits(self):
        compiler,base=build(True,True)
        binary=lower(compiler,base)[0]
        limit=2**64-1
        cases=[
            (16251744008520426663,12360139304580175338,16427407721254806062,14874279255224901629,4843972721305568704),
            (6448739639015710673,15171840450915873887,15576536846130925579,15634014164226255326,5527652509102869839)]
        for bound in (2**62,2**63):
            for e in range(bound-2,bound+3):
                for c,d in [(0,limit),(limit,0),(limit-1,limit),(e,e+1)]:
                    cases.append((limit-2,limit-3,c,d,e))
        for a,b,c,d,e in cases:
            minted=min(amount*e//reserve for amount,reserve in [(a,c),(b,d)] if reserve)
            self.assertTrue(0<minted<=limit)
            for floor in (minted,minted+1):
                case=dict(inputs=dict(zip(('op',*'abcdefghi'),[5,a,b,c,d,e,floor,0,0,0])),
                          accounts={'out':dict.fromkeys(('status',*'pqrst'),123)},status=int(floor>minted))
                state=dev.simulate(compiler,binary,case)['state']
                if floor==minted:
                    self.assertEqual([state['out.'+name] for name in ('status',*'pqrst')],
                        [1,minted,(minted*c+e-1)//e,(minted*d+e-1)//e,0,0])

    def test_nonzero_previous_flag(self):
        compiler,base=build(True,True)
        binary=lower(compiler,base)[0]
        for amount in (0,28892497495):
            case=dict(inputs=dict(zip(('op',*'abcdefghi'),[1,66136378010,81298349842,10000,75361240923,amount,0,0,0,0])),
                      accounts={'out':dict.fromkeys(('status',*'pqrst'),2**64-1)},status=0)
            state=dev.simulate(compiler,binary,case)['state']
            self.assertEqual([state['out.'+key] for key in ('status',*'pqrst')],
                             [1,81298349842,5937108919,int(amount<=5937108919),0,0])

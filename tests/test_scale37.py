"""Two-bit normalization and the entry validity conditions for the shared divider."""
import unittest
import z3 as z


class Scale37(unittest.TestCase):
    def test_normalization(self):
        # N=hi*B+lo < d*B. Scaling by four preserves the Euclidean quotient.
        B = 1 << 64
        d, hi, lo, carry, low, q, r = z.Ints('d hi lo carry low q r')
        solver = z.Solver()
        solver.add(4*d <= B-1, 8*d > B-1, 0 < hi, hi < d, 0 <= lo, lo < B,
                   lo*4 == carry*B+low, 0 <= low, low < B,
                   r >= 0, r < d)
        total = (4*hi + carry)*B + low
        solver.add(z.Or(4*d < B//2, 4*d >= B, carry < 0, carry > 3,
                        4*hi+carry >= 4*d, total != 4*(hi*B+lo),
                        4*r < 0, 4*r >= 4*d,
                        z.simplify(q*(4*d)+4*r-4*(q*d+r),som=True)!=0))
        self.assertEqual(solver.check(),z.unsat)

    def test_boundaries(self):
        B = 1 << 64
        for d in (2**61-1,2**61,2**61+1,2**62-1,2**62,2**62+1):
            self.assertEqual(4 <= (B-1)//d <= 7, 2**61 <= d < 2**62)
            for hi in (1,d-1):
                for lo in (0,1,2**62-1,2**62,B-1):
                    numerator=hi*B+lo
                    self.assertEqual(divmod(numerator*4,d*4),
                                     (numerator//d,4*(numerator%d)))

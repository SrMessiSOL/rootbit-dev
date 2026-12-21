import hashlib
import unittest
from rb.dev import simulate
from rb.trim36 import lower
from compare.trim36_check import build, compare


class TrimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.new = build(False), build(True)

    def test_layout_and_guards(self):
        self.assertEqual(hashlib.sha256(self.new[1]).hexdigest(),
                         '7d3a4a5057b0af7db1b4305a4adf6f79c86c6592bfe88b9398abc0b07789dbf9')
        self.assertEqual(compare(self.base, self.new), {3:4,4:4,7:24,8:25,11:2,12:28})

    def test_unrecognized_build(self):
        with self.assertRaisesRegex(ValueError,'unrecognized'):
            lower(self.base[0], self.base[1][:-8])

    def test_cap_boundary_and_unknown_selectors(self):
        for op, budget, status in [(7,91492610144-i,0) for i in range(40)] + [
                (7,91492610145,1),(7,9999999,1),(0,0,1),(15,0,1),(2**64-1,0,1)]:
            data = dict.fromkeys(('op',*'abcdefghi'),0)
            data.update(op=op,a=budget,b=budget)
            case = dict(inputs=data, accounts={'out':dict.fromkeys(('status',*'pqrst'),123)},status=status)
            answers = [simulate(c,b,case) for c,b in (self.base,self.new)]
            self.assertEqual(answers[0]['state'],answers[1]['state'])

    def test_compact_paths(self):
        from compare.trim36_check import compare_groups
        compact = build(True, True)
        self.assertEqual(hashlib.sha256(compact[1]).hexdigest(),
                         '6b81a11393909280082b283fcf258cb9f1baa951ff0026177559977079ef9986')
        self.assertEqual(compare_groups(*self.new,*compact,range(1,15)),
                         dict(enumerate([8,1,4,4,5,1,24,25,3,1,2,28,8,2],1)))

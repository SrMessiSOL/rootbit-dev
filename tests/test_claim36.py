import unittest
from compare.claim36 import claim, MAX


class ClaimSpec(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(claim(2, 3, 1, 5), (1, 3, 1, 0, 0, 0))
        self.assertEqual(claim(MAX, MAX, 0, MAX), (1, MAX, MAX, 0, 0, 0))
        self.assertEqual(claim(0, 1, 1, 7), (1, 0, 0, 0, 0, 0))

    def test_rejected(self):
        for args in [(0, 0, 0, 1), (2, 1, 0, 0), (1, 1, 2, 0)]:
            self.assertIsNone(claim(*args))
        for x in (-1, MAX+1, True):
            with self.assertRaises(ValueError):
                claim(1, 1, 1, x)

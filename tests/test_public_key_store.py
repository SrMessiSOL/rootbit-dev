import unittest
from rb import ir
from rb.language import Program
from rb.verify import verify, VerificationError

SOURCE = """program keycopy
input desired:pubkey amount:u64
account sender signer
account book mut owned field:pubkey previous:pubkey
invariant book.previous == old(book.field)
invariant book.field == desired
book.previous = book.field
book.field = desired
accept"""


def verify_text(text):
    return verify(Program(ir.encode(text)))


class KeyAssignment(unittest.TestCase):
    def test_sources(self):
        for key in ('desired','sender.key','sender.owner','book.previous'):
            with self.subTest(key=key):
                text = SOURCE.replace('== desired','== '+key).replace('= desired\naccept','= '+key+'\naccept')
                self.assertEqual(verify_text(text)['status'],'proved')

    def test_invalid_source(self):
        for bad in ('amount','0','desired + 0','absent'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_text(SOURCE.replace('= desired\naccept','= '+bad+'\naccept'))

    def test_old_value_distinguished(self):
        with self.assertRaises(VerificationError):
            verify_text(SOURCE.replace('== desired','== old(book.field)'))

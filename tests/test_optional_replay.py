"""Synthetic receipts. No benchmark executables are needed."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from compare.optional_replay import pinned, verify_rows


class ReplayMatrix(unittest.TestCase):
    def test_shape_and_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'receipt.csv'
            with path.open('w') as out:
                out.write('impl,group,operation,case,cu,bytes\n')
                for op in range(1,15):
                    for case in range(10000):
                        out.write(f'rootbit,full,{op},{case},42,10184\n')
            original = path.read_bytes()
            digest = hashlib.sha256(original).hexdigest()
            verify_rows(path, 10184)
            pinned(path, digest)
            for bad in (original[:original.index(b'rootbit,full,14,0,')],
                        original.replace(b'full,1,1,', b'full,1,0,', 1),
                        original.replace(b'full,1,0,', b'full,1,1,', 1),
                        original.replace(b'rootbit', b'other', 1),
                        original.replace(b'42,10184', b'0,10184', 1),
                        original.replace(b'42,10184', b'42,1', 1),
                        original[:original.rfind(b'rootbit,')],
                        original + b'rootbit,full,14,9999,42,10184\n'):
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    verify_rows(path, 10184)
            path.write_bytes(original.replace(b'42,10184',b'43,10184',1))
            verify_rows(path, 10184)
            with self.assertRaises(ValueError):
                pinned(path, digest)
            path.write_bytes(original)
            with self.assertRaises(ValueError):
                pinned(path, '0'*64)

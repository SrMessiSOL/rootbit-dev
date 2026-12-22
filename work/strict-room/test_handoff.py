import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

BASE = "a" * 40
HEAD = "b" * 40
CASE = dict(category="arithmetic", inputs=[1, 2], expected=[3])


def packet(cases=None, **extra):
    return json.dumps(dict(baseline=BASE, submission=HEAD,
                           cases=[CASE] if cases is None else cases, **extra)).encode()


def run(raw, base=BASE, head=HEAD, approved=None):
    digest = hashlib.sha256(raw if approved is None else approved).hexdigest()
    return subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("handoff.py")),
                           "--baseline", base, "--submission", head, "--approved-sha256", digest],
                          input=raw, capture_output=True, env={}, timeout=5)


class Tests(unittest.TestCase):
    def reject(self, *args, **kwargs):
        result = run(*args, **kwargs)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, b"", b"Handoff rejected\n"))

    def test_valid(self):
        result = run(packet())
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout,
                         b'{"cases":[{"category":"arithmetic","expected":[3],"inputs":[1,2]}]}\n')

    def test_pins(self):
        self.reject(packet() + b" ", approved=packet())
        self.reject(packet(), head="c" * 40)
        self.reject(packet(), base="d" * 40)
        self.reject(packet().replace(BASE.encode(), b"a"), base="a")

    def test_invalid(self):
        for raw in (b"{", b"\xff", b"[" * 2000, packet() + b" " * 65536,
                    packet().replace(b'"expected":', b'"expected":[],"expected":'),
                    packet(note="text"), packet([]), packet([CASE, CASE]),
                    packet([CASE, dict(CASE, expected=[4])]),
                    packet([dict(CASE, inputs=[i]) for i in range(65)])):
            with self.subTest(size=len(raw)):
                self.reject(raw)

    def test_fields(self):
        for change in (dict(category="other"), dict(url="https://example.invalid"),
                       dict(inputs=[True]), dict(expected=[1.0]), dict(inputs=["/path"]),
                       dict(expected=[]), dict(inputs=[0]*33), dict(expected=[2**63])):
            with self.subTest(change=change):
                self.reject(packet([dict(CASE, **change)]))


if __name__ == "__main__":
    unittest.main()

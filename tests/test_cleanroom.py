"""Deterministic regression and differential cases for the compiler and simulator."""
from pathlib import Path
import random
import tempfile
import unittest
from rb import ir, dev, project, equiv, frontend, client
from rb.compiler import Compiler
from rb.language import Program

SEEDS = (0x26936, 0xCE11, 0xB17)


def compile_case(source):
    blob = ir.encode(source)
    compiler = Compiler(Program(blob))
    return blob, compiler, compiler.build()[0]


class CleanRoom(unittest.TestCase):
    def test_status_and_unsigned_payloads(self):
        _, compiler, image = compile_case("""program wallet
input n:u64
account auth signer
account state mut owned v:u64
state.v = n
accept
""")
        def simulate(n, **options):
            return dev.simulate(compiler, image, dict(inputs={'n': n},
                accounts={'state': {'v': 0}}, **options))
        for seed in SEEDS:
            rng = random.Random(seed)
            for n in [0, 1, 2**63, 2**64-1] + [rng.getrandbits(64) for _ in range(64)]:
                with self.subTest(seed=seed, n=n):
                    expected = simulate(n, status=0)
                    self.assertEqual(expected['state']['state.v'], n)
                    self.assertEqual(simulate(n), expected)
        for invalid in (False, 0.0, '0', None, 1):
            with self.assertRaises(ValueError):
                simulate(1, status=invalid)
        with self.assertRaises(ValueError):
            simulate(1, unsigned=['auth'])

    def test_alias_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'sample'
            project.create(root)
            main = root / 'src/main.root'
            for seed in SEEDS:
                rng = random.Random(seed)
                member = 'v' + str(rng.randrange(100000))
                for lib, name in [('leftlib', '_'+member), ('rightlib', member)]:
                    path = root / (lib+'.root')
                    path.write_text(f'fn {name}(n) = n + 1\n')
                    project.change(root, path)
                for i in range(32):
                    a = 'tag'+str(rng.randrange(100000))
                    b = a + ('_' if i % 2 else 'x')
                    names = [a+'___'+member, b+'__'+member]
                    deps = [f'use leftlib as {a}', f'use rightlib as {b}']
                    rng.shuffle(deps)
                    main.write_text('program demo\n'+'\n'.join(deps)+'\n')
                    with self.subTest(seed=seed, i=i):
                        if len(set(names)) < 2:
                            with self.assertRaisesRegex(ValueError, 'collision'):
                                project.source(main)
                        else:
                            expanded = project.source(main)
                            for name in names:
                                self.assertIn('fn '+name+'(', expanded)

    def test_clock_translation(self):
        for field in ('slot', 'unix_timestamp'):
            blob, compiler, image = compile_case(f"""program chrono
input n:u64
account time clockvar
account state mut owned v:u64
ensures state.v == time.{field}
require n > 0
state.v = time.{field}
accept
""")
            result = equiv.compare(blob, compiler, image)
            for phase in ('before','after'):
                self.assertEqual(result[phase]['status'], 'proved')
                self.assertTrue(result[phase]['includes_entry'])

    def test_attributes_and_errors(self):
        text = client.typed(dict(inputs=[dict(name='unitCost',type='u64')],
            accounts=[dict(name='feeWallet',address=None,signer=True,writable=False)],
            errors={'PriceHigh':16}), rust=True)
        self.assertEqual(text.count('#[allow(non_snake_case)]'), 2)
        self.assertIn('#[allow(non_upper_case_globals)]\npub const ERROR_PriceHigh',text)
        for declaration in ('checked enum Shade Red Blue','ensures n > 0','invariant n > 0'):
            self.assertIn('else 29', frontend.lower_errors(
                declaration+'\nerror Low = 29\nrequire n > 0 else Low'))

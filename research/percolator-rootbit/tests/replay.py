"""Offline exact-integer reference replay of emitted sBPF instructions.

Run: python3 tests/replay.py --compiler /path/to/pinned/rootbit-dev
This uses Rootbit's local simulator, not a validator or LiteSVM.
"""
import argparse
import hashlib
import itertools
import json
import random
import statistics
import sys
from pathlib import Path

MASK = (1 << 64) - 1
EDGE = [0, 1, 2, 3, (1 << 32) - 1, 1 << 32, (1 << 63) - 1,
        1 << 63, MASK - 1, MASK]
ROOT = Path(__file__).resolve().parents[1]

def limbs(x, count):
    return [(x >> (64 * i)) & MASK for i in range(count)]

def div_cases(rng, samples):
    cases = list(itertools.product(EDGE, repeat=3))
    cases.extend((rng.getrandbits(64), rng.getrandbits(64), rng.getrandbits(64))
                 for _ in range(samples))
    cases.extend((rng.getrandbits(64), rng.getrandbits(64), 0)
                 for _ in range(20))
    return cases

def div_case(name, a, b, d):
    fields = {"quotient__rb17lo": 0xDEADBEEF, "quotient__rb17hi": 0x12345678}
    if name == "mul_div_floor_rem":
        fields["remainder"] = 0xFACE
    expected = fields.copy()
    if d:
        q, r = divmod(a * b, d)
        if name == "mul_div_ceil":
            q += bool(r)
        expected["quotient__rb17lo"], expected["quotient__rb17hi"] = limbs(q, 2)
        if name == "mul_div_floor_rem":
            expected["remainder"] = r
    return {"inputs":{"a":a,"b":b,"d":d}, "accounts":{"result":fields},
            "status":0 if d else 100,
            "expect":{f"result.{k}":v for k,v in expected.items()}}

def mul_cases(rng, samples):
    wide_edge = [0, 1, MASK - 1, MASK, 1 << 64, (1 << 64) + 1,
                 (1 << 127) - 1, 1 << 127, (1 << 128) - 2, (1 << 128) - 1]
    cases = list(itertools.product(wide_edge, repeat=2))
    cases.extend((rng.getrandbits(128), rng.getrandbits(128)) for _ in range(samples))
    for a,b in cases:
        al,ah = limbs(a,2)
        bl,bh = limbs(b,2)
        yield {"inputs":{"a_lo":al,"a_hi":ah,"b_lo":bl,"b_hi":bh},
               "accounts":{"result":{f"limb{i}":0 for i in range(4)}},
               "expect":{f"result.limb{i}":v for i,v in enumerate(limbs(a*b,4))}}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--compiler", type=Path, required=True)
    p.add_argument("--samples", type=int, default=300)
    p.add_argument("--seed", type=int, default=20261223)
    args = p.parse_args()
    if not (0 <= args.samples <= 10000):
        p.error("samples must be 0..10000")
    pin = json.loads((ROOT / "compiler-blobs.json").read_text())
    compiler = args.compiler.resolve()
    for path, expected in pin["git_blob_sha1"].items():
        data = (compiler / path).read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if actual != expected:
            raise RuntimeError(f"compiler blob mismatch: {path}")
    sys.path.insert(0, str(compiler))
    from rb import __version__, ir, project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    rng = random.Random(args.seed)
    dc = div_cases(rng, args.samples)
    names = ("mul_div_floor", "mul_div_ceil", "mul_div_floor_rem", "widening_mul")
    report = {"compiler": __version__, "seed":args.seed, "random_samples":args.samples,
              "measurement":"local simulator instruction count, not actual SVM CU", "kernels":{}}
    for name in names:
        src = ROOT / "src" / (name + ".root")
        c = Compiler(Program(ir.encode(project.source(src))))
        elf, _ = c.build()
        steps = []
        rejected = 0
        cases = mul_cases(rng,args.samples) if name == "widening_mul" else (div_case(name,*v) for v in dc)
        for i, case in enumerate(cases):
            try:
                out = simulate(c, elf, case)
            except Exception as exc:
                raise RuntimeError(f"{name}: case {i} failed") from exc
            if out["status"]:
                rejected += 1
            else:
                steps.append(out["local_cu"])
        report["kernels"][name] = {"passed":len(steps)+rejected,"accepted":len(steps),
          "zero_denominator_rejections":rejected,"elf_bytes":len(elf),
          "elf_sha256":hashlib.sha256(elf).hexdigest(),
          "accepted_local_steps_min":min(steps),
          "accepted_local_steps_mean":round(statistics.mean(steps),3),
          "accepted_local_steps_max":max(steps)}
    print(json.dumps(report,indent=2))

if __name__ == "__main__":
    main()

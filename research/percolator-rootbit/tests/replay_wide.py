"""Replay full-width arithmetic against Python arbitrary-precision integers.

Each ELF is compiled once, then evaluated by the pinned Rootbit offline
instruction simulator. Counts are simulator steps, not validator compute units.
The composed long division feeds actual outputs between invocations: it is
a host-side experiment, NOT a single on-chain division program.
"""
import argparse
import collections
import hashlib
import itertools
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASK = (1 << 64) - 1
U256_MAX = (1 << 256) - 1
SENTINEL = 0xABCD9876


def digits(prefix, value, n):
    assert 0 <= value < 1 << (64*n)
    return {f"{prefix}{i}": (value >> (64*i)) & MASK for i in range(n)}


def integer(values, prefix, n):
    return sum(values[f"{prefix}{i}"] << (64*i) for i in range(n))


def edges(bits):
    m = (1 << bits) - 1
    vals = {0, 1, 2, m, m - 1, 1 << (bits - 1), (1 << (bits - 1)) - 1}
    for b in range(32, bits, 32):
        vals.update({(1 << b) - 1, 1 << b, (1 << b) + 1})
    return sorted(vals)


def unique(values):
    return list(dict.fromkeys(values))


def pairs(bits, rng, samples):
    e = edges(bits)
    values = list(itertools.product(e, repeat=2))
    for _ in range(samples):
        k = rng.randrange(1,bits+1)
        j = rng.randrange(1,bits+1)
        values.append((rng.getrandbits(k),rng.getrandbits(j)))
    return unique(values)


def positive_divisors():
    return [1, 2, (1<<32)-1, 1<<32, (1<<32)+1, (1<<63)-1, 1<<63, MASK-1, MASK]


def make_case(inputs, out, status=0):
    old = {k:SENTINEL for k in out}
    expected = old if status else out
    return {"inputs":inputs,"accounts":{"result":old},"status":status,
            "expect":{f"result.{k}":v for k,v in expected.items()}}


def binary_case(name, a, b):
    inputs = digits("a",a,4) | digits("b",b,4)
    if name == "u256_cmp":
        return make_case(inputs,{"relation":0 if a<b else 2 if a>b else 1})
    if name == "u256_widening_mul":
        return make_case(inputs,digits("limb",a*b,8))
    if name == "u256_add":
        value = a+b
        status = 101 if value>U256_MAX else 0
    elif name == "u256_sub":
        value = a-b
        status = 102 if value<0 else 0
    else:
        raise ValueError(name)
    return make_case(inputs,digits("limb",value & U256_MAX,4),status)


def mul128_case(a,b,original):
    inputs = digits("a",a,2) | digits("b",b,2)
    if original:
        inputs = {"a_lo":inputs["a0"],"a_hi":inputs["a1"],
                  "b_lo":inputs["b0"],"b_hi":inputs["b1"]}
    return make_case(inputs,digits("limb",a*b,4))


def single_div_case(a,d,n):
    out = digits("q",a//d if d else 0,n) | {"remainder":a%d if d else 0}
    return make_case(digits("a",a,n)|{"d":d},out,100 if not d else 0)


def step_case(r,d,bit):
    status = 100 if not d else 103 if bit>1 else 104 if r>=d else 0
    q,rem = divmod(2*r+bit,d) if status==0 else (0,0)
    assert status or q in (0,1)
    return make_case(digits("r",r,4)|digits("d",d,4)|{"bit":bit},
                     digits("r",rem,4)|{"quotient_bit":q},status)


def step_cases(rng,samples):
    triples = []
    for d in edges(256):
        rems = {0,d,U256_MAX}
        if d: rems |= {d-1,d//2,max(0,d-2)}
        for r in rems:
            for bit in (0,1,2):
                triples.append((r,d,bit))
    for _ in range(samples):
        d = rng.getrandbits(rng.randrange(1,257)) or 1
        r = rng.randrange(d)
        triples.append((r,d,rng.randrange(2)))
    for _ in range(max(1,samples//5)):
        d = rng.getrandbits(256) or 1
        r = rng.randrange(d,U256_MAX+1)
        triples.append((r,d,rng.randrange(2)))
    return unique(triples)


def check_compiler(compiler):
    pin = json.loads((ROOT / "compiler-blobs.json").read_text())
    for path,expected in pin["git_blob_sha1"].items():
        b=(compiler/path).read_bytes()
        actual=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
        if actual!=expected:
            raise RuntimeError(f"compiler blob mismatch: {path}")
    return pin


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=250)
    cli.add_argument("--composition-samples",type=int,default=4)
    cli.add_argument("--seed",type=int,default=20261224)
    cli.add_argument("--only",nargs="+")
    cli.add_argument("--no-composition",action="store_true")
    args=cli.parse_args()
    if not 0<=args.samples<=10000 or not 0<=args.composition_samples<=100:
        cli.error("samples out of range")
    compiler=args.compiler.resolve()
    pin=check_compiler(compiler)
    sys.path.insert(0,str(compiler))
    from rb import __version__, ir, project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    rng=random.Random(args.seed)
    pair256=pairs(256,rng,args.samples)
    pair128=pairs(128,rng,args.samples)
    divs={}
    for n in (4,8):
        width=n*64
        values=itertools.product(edges(width),[0]+positive_divisors())
        divs[n]=unique(list(values)+[(rng.getrandbits(width),rng.getrandbits(64))
                                       for _ in range(args.samples)])
    step_vectors=step_cases(rng,args.samples)
    kernels={
        "u256_add":(binary_case("u256_add",*v) for v in pair256),
        "u256_sub":(binary_case("u256_sub",*v) for v in pair256),
        "u256_cmp":(binary_case("u256_cmp",*v) for v in pair256),
        "u256_widening_mul":(binary_case("u256_widening_mul",*v) for v in pair256),
        "widening_mul":(mul128_case(*v,True) for v in pair128),
        "widening_mul_radix32":(mul128_case(*v,False) for v in pair128),
        "u256_div_u64":(single_div_case(*v,4) for v in divs[4]),
        "u512_div_u64":(single_div_case(*v,8) for v in divs[8]),
        "u256_div_step":(step_case(*v) for v in step_vectors),
    }
    if args.only and not set(args.only)<=kernels.keys():
        cli.error("unknown kernel")
    programs={}
    def program(name):
        if name not in programs:
            src=ROOT/"src"/(name+".root")
            c=Compiler(Program(ir.encode(project.source(src))))
            binary,_=c.build()
            programs[name]=c,binary
        return programs[name]

    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,
            "measurement":"local simulator instruction count, not actual SVM CU",
            "kernels":{}}
    for name,cases in kernels.items():
        if args.only and name not in args.only: continue
        c,binary=program(name)
        steps=[]
        errors=collections.Counter()
        for i,case in enumerate(cases):
            try:
                out=simulate(c,binary,case)
            except Exception as exc:
                raise RuntimeError(f"{name}: case {i}: {case['inputs']}") from exc
            if out["status"]: errors[str(out["status"])]+=1
            else: steps.append(out["local_cu"])
        report["kernels"][name]={"passed":len(steps)+sum(errors.values()),"accepted":len(steps),
            "expected_rejections":dict(sorted(errors.items())),"elf_bytes":len(binary),
            "elf_sha256":hashlib.sha256(binary).hexdigest(),
            "accepted_local_steps_min":min(steps),"accepted_local_steps_mean":round(statistics.mean(steps),3),
            "accepted_local_steps_max":max(steps)}
        print(f"{name}: {report['kernels'][name]['passed']} passed",file=sys.stderr,flush=True)
    if not args.no_composition and not args.only:
        # Compose 512 calls to the *same* compiled division-round kernel.
        # No host-side arithmetic is used to update remainder/quotient.
        # The independent Python oracle checks each round and final output.
        c,binary=program("u256_div_step")
        wide,bwide=program("u256_widening_mul")
        scenarios=[
            (0,0,1),(1,U256_MAX,U256_MAX),
            (U256_MAX,U256_MAX,U256_MAX),
            (U256_MAX,U256_MAX,1), # quotient wider than u256
            (1<<128,1<<128,(1<<255)+1),
            (U256_MAX-1, U256_MAX-2, (1<<255)+21),
        ]
        scenarios += [(rng.getrandbits(256),rng.getrandbits(256),rng.getrandbits(256) or 1)
                      for _ in range(args.composition_samples)]
        overflow=0
        ceil_overflow=0
        rounds=0
        steps=0
        for i,(a,b,d) in enumerate(scenarios):
            prod=simulate(wide,bwide,binary_case("u256_widening_mul",a,b))
            numerator=integer(prod["state"],"result.limb",8)
            r=q=0
            for k in reversed(range(512)):
                next_bit=(numerator>>k)&1
                out=simulate(c,binary,step_case(r,d,next_bit))
                r=integer(out["state"],"result.r",4)
                q=(q<<1)|out["state"]["result.quotient_bit"]
                rounds+=1
                steps+=out["local_cu"]
            eq,er=divmod(a*b,d)
            assert (q,r)==(eq,er),f"composed division failed at scenario {i}"
            # Width and rounding are observed on host only, not enforced by
            # the on-chain step. No claim of complete checked mul-div ABI.
            overflow+=q>U256_MAX
            ceil_overflow+=q+bool(r)>U256_MAX
            print(f"composition {i+1}/{len(scenarios)} passed",file=sys.stderr,flush=True)
        report["composition"]={"passed":len(scenarios),"division_round_invocations":rounds,
            "wide_product_invocations":len(scenarios),"division_round_simulator_steps":steps,
            "floor_quotient_exceeds_u256":overflow,
            "ceil_quotient_exceeds_u256":ceil_overflow,
            "scope":"host composition of separately compiled arithmetic kernels; not a single SBF program"}
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

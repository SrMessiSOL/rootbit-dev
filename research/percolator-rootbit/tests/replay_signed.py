"""Replay checked I256 arithmetic against exact Python integer semantics."""
import argparse
import collections
import hashlib
import itertools
import json
import random
import statistics
import sys
from pathlib import Path
from replay_wide import ROOT, U256_MAX, digits, unique, make_case, check_compiler

MIN=-(1<<255)
MAX=(1<<255)-1
MASK=U256_MAX


def signed_digits(prefix,x):
    return digits(prefix,x&MASK,4)


def accepted(x):
    return MIN<=x<=MAX


def signed_edges():
    vals={MIN,MIN+1,MIN+2,MAX,MAX-1,MAX-2,-2,-1,0,1,2}
    for i in range(32,255,32):
        for k in (-1,0,1):
            v=(1<<i)+k
            vals.update((v,-v))
    return sorted(vals)


def binary_case(name,a,b):
    inp=signed_digits("a",a)|signed_digits("b",b)
    if name=="i256_cmp":
        return make_case(inp,{"relation":0 if a<b else 2 if a>b else 1})
    q=a+b if name=="i256_add" else a-b
    return make_case(inp,signed_digits("limb",q),0 if accepted(q) else 110)


def unary_case(name,a):
    q=abs(a) if name=="i256_abs_u256" else -a
    status=110 if name=="i256_neg" and not accepted(q) else 0
    return make_case(signed_digits("a",a),signed_digits("limb",q),status)


def div_case(a,d):
    q=a//d if d else 0
    return make_case(signed_digits("a",a)|digits("d",d,4),signed_digits("q",q),
                     0 if d else 100)


def mul_case(a,b,d):
    q=a*b//d if d else 0
    status=100 if not d else 0 if accepted(q) else 110
    return make_case(digits("a",a,4)|signed_digits("b",b)|digits("d",d,4),
                     signed_digits("q",q),status)


def random_signed(rng):
    v=rng.getrandbits(rng.randrange(1,256))
    return -v if rng.randrange(2) else v


def vectors(rng,samples):
    e=signed_edges()
    divisors=[0,1,2,3,1<<32,1<<64,1<<128,1<<192,1<<255,MASK]
    pairs=unique(list(itertools.product(e,repeat=2))+[(random_signed(rng),random_signed(rng)) for _ in range(samples)])
    unaries=unique(e+[random_signed(rng) for _ in range(samples)])
    # Small exact integer examples, width changes and negative rounding.
    representative=[MIN,MIN+1,MAX,MAX-1,-5,-3,-2,-1,0,1,2,3,5]
    divs=list(itertools.product(representative,[0,1,2,3,7,1<<255,MASK]))
    divs += [(a,divisors[i%len(divisors)]) for i,a in enumerate(e)]
    for _ in range(samples):
        d=rng.getrandbits(rng.randrange(1,257)) or 1
        divs.append((random_signed(rng),d))
    # Exercise strict mathematical range/rounding on synthetic numbers;
    # no protocol-specific inputs or calls.
    muls=list(itertools.product((0,1,3,1<<128),(-3,-1,0,1,3),(0,1,2,3,7,1<<128)))
    muls += [(1,MIN,1),(1,MAX,1),(1,MIN,MASK),(1,MAX,MASK),
             (MASK,0,1),(MASK,MIN,MASK),(MASK,MAX,MASK)]
    for i in range(samples):
        d=rng.getrandbits(rng.randrange(1,257)) or 1
        if i%3==0:
            a=rng.getrandbits(256)
        else:
            a=rng.randrange(d+1)
        b=random_signed(rng)
        muls.append((a,b,d))
    return pairs,unaries,unique(divs),unique(muls)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=160)
    cli.add_argument("--seed",type=int,default=20261226)
    cli.add_argument("--only",nargs="+")
    args=cli.parse_args()
    if not 0<=args.samples<=10000:cli.error("sample setting out of range")
    compiler=args.compiler.resolve()
    pin=check_compiler(compiler)
    sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    pairs,unaries,divs,muls=vectors(random.Random(args.seed),args.samples)
    kernels={name:[binary_case(name,a,b) for a,b in pairs]
             for name in ("i256_add","i256_sub","i256_cmp")}
    kernels.update({name:[unary_case(name,a) for a in unaries]
                   for name in ("i256_abs_u256","i256_neg")})
    kernels["floor_div_signed_conservative"]=[div_case(*v) for v in divs]
    kernels["wide_signed_mul_div_floor"]=[mul_case(*v) for v in muls]
    if args.only and not set(args.only)<=kernels.keys():cli.error("unknown kernel")
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,
            "measurement":"local simulator instruction count, not actual SVM CU","kernels":{}}
    for name,cases in kernels.items():
        if args.only and name not in args.only:continue
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
        elf,_=c.build()
        errors=collections.Counter()
        steps=[]
        for i,case in enumerate(cases):
            try:out=simulate(c,elf,case)
            except Exception as exc:raise RuntimeError(f"{name}: case {i}: {case['inputs']}") from exc
            if out["status"]:errors[str(out["status"])]+=1
            else:steps.append(out["local_cu"])
            if i%250==249:print(f"{name}: {i+1} cases replayed",file=sys.stderr,flush=True)
        report["kernels"][name]={"passed":len(cases),"accepted":len(steps),
            "expected_rejections":dict(sorted(errors.items())),
            "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),
            "accepted_local_steps_min":min(steps),"accepted_local_steps_mean":round(statistics.mean(steps),3),
            "accepted_local_steps_max":max(steps)}
        print(f"{name}: {len(cases)} passed",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

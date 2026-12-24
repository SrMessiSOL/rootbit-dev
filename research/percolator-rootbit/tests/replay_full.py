"""Full-width checked mul/div replay (one ELF per complete operation).

The oracle uses Python big integers. The optional correction telemetry is
validated independently from exact division. All state is synthetic.
"""
import argparse
import collections
import hashlib
import json
import random
import statistics
import sys

from replay_wide import (ROOT, U256_MAX as M, MASK, digits, edges, unique,
                         make_case, check_compiler)

B = 1 << 32
NMAX = (1 << 512) - 1


def correction_count(r, d, digit):
    assert 0 <= r < d and (1<<255) <= d <= M and 0 <= digit < B
    q, rem = divmod(r*B+digit,d)
    estimate=min(B-1, (r >> 192) // (d >> 224))
    difference=estimate-q
    assert 0 <= difference <= 2
    return q,rem,difference


def normalized_digit_case(r,d,digit):
    status=100 if d==0 else 107 if d<(1<<255) else 103 if digit>=B else 104 if r>=d else 0
    q,rem,c=correction_count(r,d,digit) if not status else (0,0,0)
    return make_case(digits("r",r,4)|digits("d",d,4)|{"next_digit":digit},
                     digits("r",rem,4)|{"quotient_digit":q,"corrections":c},status)


def correction_vectors(rng,samples):
    values=[]
    chosen={}
    for _ in range(max(samples,200)):
        d=(1<<255)|rng.getrandbits(255)
        r=rng.randrange(d)
        digit=rng.randrange(B)
        values.append((r,d,digit))
        c=correction_count(r,d,digit)[2]
        chosen.setdefault(c,(r,d,digit))
    # Deterministically ensure each correction path is represented.
    for _ in range(20000):
        if len(chosen)==3: break
        d=(1<<255)|rng.getrandbits(255)
        r=rng.randrange(d)
        digit=rng.randrange(B)
        c=correction_count(r,d,digit)[2]
        chosen.setdefault(c,(r,d,digit))
    assert set(chosen)=={0,1,2}, "missing correction distance coverage"
    boundaries=[]
    for d in (0,1,(1<<255)-1,1<<255,(1<<255)+1,M-1,M):
        for r in {0,d//2,d,max(0,d-1),M}:
            for digit in (0,1,B-1,B):
                boundaries.append((r,d,digit))
    return unique(boundaries+values[:samples]+list(chosen.values())), chosen


def oracle_corrections(n,d):
    assert d and n//d<=M
    shift=256-d.bit_length()
    dn=d<<shift
    nn=n<<shift
    assert nn<=NMAX
    r=nn>>256
    q=0
    csum=0
    for i in reversed(range(8)):
        digit=(nn>>(32*i))&(B-1)
        qi,r,c=correction_count(r,dn,digit)
        csum+=c
        q=q*B+qi
    assert (q,r>>shift)==divmod(n,d) and r%(1<<shift)==0
    return csum


def div_case(n,d,normalized):
    status=100 if not d else 107 if normalized and d<1<<255 else 108 if (n>>256)>=d else 0
    q,r=divmod(n,d) if status==0 else (0,0)
    csum=oracle_corrections(n,d) if not status else 0
    return make_case(digits("a",n,8)|digits("d",d,4),
                     digits("q",q,4)|digits("r",r,4)|{"corrections":csum},status)


def mul_div_case(a,b,d,ceil):
    n=a*b
    status=100 if not d else 108 if (n>>256)>=d else 0
    q,r=divmod(n,d) if status==0 else (0,0)
    csum=oracle_corrections(n,d) if not status else 0
    if ceil and not status and r:
        if q==M:
            status=109
        else:
            q+=1
    out=digits("q",q,4)|{"corrections":csum}
    if not ceil:out|=digits("r",r,4)
    return make_case(digits("a",a,4)|digits("b",b,4)|digits("d",d,4),out,status)


def divisors_width():
    # Both sides of whole-word and inner-digit normalization boundaries.
    widths=(1,2,31,32,33,63,64,65,95,96,97,127,128,129,159,160,161,191,192,193,223,224,225,255,256)
    return [1<<(k-1) for k in widths]


def full_vectors(rng,samples,chosen):
    divs=[(0,0),(0,1),(1,1),(NMAX,1),(NMAX,M),(M,M),(M-1,M),
          (M*M,M),(M*M,M-1),(M*(M-2)+1,M-2),(0,M)]
    # Leading digit estimates 0/1/2 corrections, embedded in full division.
    for r,d,digit in chosen.values():
        divs.append((r*B+digit,d))
    for i,d in enumerate(divisors_width()):
        q=(M if i%3==0 else rng.getrandbits(256))
        rem=(d-1 if i%2 else 0)
        divs.append((q*d+rem,d))
        if i%4==0:divs.append((d<<256,d))
    normalized=[(n,d) for n,d in divs if d>=1<<255]
    normalized += [(0,0),(0,1),(M,(1<<255)-1)]
    muls=[(0,0,0),(0,0,1),(0,M,M),(1,M,1),(M,M,1),(M,M,M),
          (M,M,M-1),(M-1,M-1,M-2),(M,1,M),(M-1,M,M),(1,1,2)]
    for i,d in enumerate(divisors_width()):
        a = d if i%3==0 else (d-1 if i%3==1 else max(1,d//2))
        b = M if i%4==0 else rng.getrandbits(256)
        muls.append((a,b,d))
    for i in range(samples):
        # Random accepted cases across arbitrary divisor widths.
        d=(1<<rng.randrange(256)) | rng.getrandbits(rng.randrange(1,257))
        d&=M
        d=d or 1
        q=rng.getrandbits(256)
        r=rng.randrange(d)
        divs.append((q*d+r,d))
        d=(1<<255)|rng.getrandbits(255)
        q=rng.getrandbits(256)
        r=rng.randrange(d)
        normalized.append((q*d+r,d))
        if i%3==0:
            a,b,d=rng.getrandbits(256),rng.getrandbits(256),rng.getrandbits(256) or 1
        else:
            d=(rng.getrandbits(rng.randrange(1,257)) or 1)
            a=rng.randrange(d)
            b=rng.getrandbits(256)
        muls.append((a,b,d))
    return unique(divs),unique(normalized),unique(muls)


def main():
    cli=argparse.ArgumentParser()
    from pathlib import Path
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=20)
    cli.add_argument("--digit-samples",type=int,default=200)
    cli.add_argument("--seed",type=int,default=20261225)
    cli.add_argument("--only",nargs="+")
    args=cli.parse_args()
    if not 0<=args.samples<=1000 or not 0<=args.digit_samples<=10000:
        cli.error("sample setting out of range")
    compiler=args.compiler.resolve()
    pin=check_compiler(compiler)
    sys.path.insert(0,str(compiler))
    from rb import __version__, ir, project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    rng=random.Random(args.seed)
    digit_vectors,chosen=correction_vectors(rng,args.digit_samples)
    divides,normalized,muls=full_vectors(rng,args.samples,chosen)
    kernels={
        "u256_div_digit_normalized":(normalized_digit_case(*v) for v in digit_vectors),
        "u512_div_u256_normalized":(div_case(*v,True) for v in normalized),
        "u512_div_u256":(div_case(*v,False) for v in divides),
        "u256_mul_div_floor_rem":(mul_div_case(*v,False) for v in muls),
        "u256_mul_div_ceil":(mul_div_case(*v,True) for v in muls),
    }
    if args.only and not set(args.only)<=kernels.keys():cli.error("unknown kernel")
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,"requested_digit_samples":args.digit_samples,
            "measurement":"local simulator instruction count, not actual SVM CU",
            "kernels":{}}
    for name,cases in kernels.items():
        if args.only and name not in args.only:continue
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
        binary,_=c.build()
        steps=[]; errors=collections.Counter(); corrections=collections.Counter()
        for i,case in enumerate(cases):
            try:
                out=simulate(c,binary,case)
            except Exception as exc:
                raise RuntimeError(f"{name}: case {i}: {case['inputs']}") from exc
            if out["status"]:
                errors[str(out["status"])]+=1
            else:
                corrections[str(out["state"]["result.corrections"])]+=1
                steps.append(out["local_cu"])
            if i%25==24:print(f"{name}: {i+1} cases replayed",file=sys.stderr,flush=True)
        report["kernels"][name]={"passed":len(steps)+sum(errors.values()),"accepted":len(steps),
            "expected_rejections":dict(sorted(errors.items())),
            "corrections_histogram":dict(sorted(corrections.items(),key=lambda kv:int(kv[0]))),
            "elf_bytes":len(binary),"elf_sha256":hashlib.sha256(binary).hexdigest(),
            "accepted_local_steps_min":min(steps),"accepted_local_steps_mean":round(statistics.mean(steps),3),
            "accepted_local_steps_max":max(steps)}
        print(f"{name}: {report['kernels'][name]['passed']} passed",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

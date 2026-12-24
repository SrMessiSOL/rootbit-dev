"""Persistent-width exact kernels and paired local simulator comparison."""
import argparse
import collections
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path
from replay_wide import ROOT, digits, unique, make_case, check_compiler, integer
from replay_full import mul_div_case
from replay_signed import mul_case

M=(1<<128)-1
H=1<<127


def expected(kind,a,b,d):
    q,r=divmod(a*b,d) if d else (0,0)
    if kind=="ceil":q+=bool(r)
    status=100 if not d else 110 if kind=="signed" and not -H<=q<H else 0
    if not status and kind!="signed":
        if (a*b)//d>M:status=108
        elif q>M:status=109
    out=digits("q",q&M,2)
    if kind=="floor":out|=digits("r",r,2)
    return make_case(digits("a",a,2)|digits("b",b&M,2)|digits("d",d,2),out,status)


def vectors(rng,samples,signed=False):
    vals=[(0,0,0),(0,0,1),(1,1,1),(1,1,2),(M,M,1),(M,M,M),
          (M,M,M-1),(M-1,M-1,M-2),(M,1,M)]
    if signed:
        vals=[(a,b if b<H else b-(M+1),d) for a,b,d in vals]
        vals += [(1,-H,1),(1,H-1,1),(1,-H,M),(1,H-1,M),(0,-H,1)]
    for i in range(1,129):
        if i%8 not in (0,1,7):continue
        d=1<<(i-1)
        b=rng.randrange(H) if signed else rng.getrandbits(128)
        if signed and i%2:b=-b
        vals.append((d,b,d))
        vals.append((d-1,b,d))
    for i in range(samples):
        d=rng.getrandbits(rng.randrange(1,129)) or 1
        a=rng.getrandbits(128) if i%3==0 else rng.randrange(d+1)
        b=rng.getrandbits(128)
        if signed and b>=H:b-=M+1
        vals.append((a,b,d))
    return unique(vals)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=160)
    cli.add_argument("--pair-samples",type=int,default=12)
    cli.add_argument("--seed",type=int,default=20261228)
    args=cli.parse_args()
    if not 0<=args.samples<=10000 or not 1<=args.pair_samples<=100:cli.error("sample setting out of range")
    compiler=args.compiler.resolve()
    pin=check_compiler(compiler)
    sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    rng=random.Random(args.seed)
    unsigned=vectors(rng,args.samples)
    signed=vectors(rng,args.samples,True)
    programs={}
    def program(name):
        if name not in programs:
            c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
            elf,_=c.build()
            programs[name]=(c,elf)
        return programs[name]
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,"requested_paired_samples":args.pair_samples,
            "measurement":"local simulator instruction count, not actual SVM CU","kernels":{},"paired":{}}
    for name,kind,wide in (
        ("u128_mul_div_floor_rem","floor","u256_mul_div_floor_rem"),
        ("u128_mul_div_ceil","ceil","u256_mul_div_ceil"),
        ("u128_i128_mul_div_floor","signed","wide_signed_mul_div_floor")):
        c,elf=program(name);errs=collections.Counter();steps=[]
        pool=signed if kind=="signed" else unsigned
        paired_pool=[]
        for i,(a,b,d) in enumerate(pool):
            case=expected(kind,a,b,d)
            try:out=simulate(c,elf,case)
            except Exception as exc:raise RuntimeError(f"{name}: case {i}: {case['inputs']}") from exc
            if out["status"]:errs[str(out["status"])]+=1
            else:
                steps.append(out["local_cu"])
                paired_pool.append((a,b,d,out))
        report["kernels"][name]={"passed":len(pool),"accepted":len(steps),
            "expected_rejections":dict(sorted(errs.items())),"elf_bytes":len(elf),
            "elf_sha256":hashlib.sha256(elf).hexdigest(),
            "accepted_local_steps_min":min(steps),"accepted_local_steps_mean":round(statistics.mean(steps),3),
            "accepted_local_steps_max":max(steps)}
        print(f"{name}: {len(pool)} passed",file=sys.stderr,flush=True)
        # Same numeric accepted vectors through both programs, excluding any
        # narrower-width rejection where the wider domains are different.
        selected=random.Random(args.seed).sample(paired_pool,min(args.pair_samples,len(paired_pool)))
        cw,ew=program(wide);small=[];large=[]
        for a,b,d,out in selected:
            wc=mul_case(a,b,d) if kind=="signed" else mul_div_case(a,b,d,kind=="ceil")
            wout=simulate(cw,ew,wc)
            assert wout["status"]==0
            q0=integer(out["state"],"result.q",2)
            q1=integer(wout["state"],"result.q",4)
            assert q0==(q1&M)
            if kind=="floor":assert integer(out["state"],"result.r",2)==integer(wout["state"],"result.r",4)
            small.append(out["local_cu"]);large.append(wout["local_cu"])
        report["paired"][name]={"wide_kernel":wide,"passed":len(selected),"compact_elf_bytes":len(elf),
                  "wide_elf_bytes":len(ew),"compact_mean_steps":round(statistics.mean(small),3),
                  "wide_mean_steps":round(statistics.mean(large),3)}
        print(f"{name}: {len(selected)} paired passed",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

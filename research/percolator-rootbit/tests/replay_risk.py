"""Replay independent integer valuation formulas on standalone Rootbit ELFs.

Inputs are synthetic quantities, never market accounts or live oracle data.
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
from replay_wide import ROOT, MASK, digits, unique, make_case, check_compiler
from replay_signed import signed_digits

MAX_Q=10**14
MAX_PRICE=10**12
MIN_A=10**14
ADL_ONE=10**15


def ceildiv(n,d):
    return -(-n//d)


def validate(q,p):
    return 120 if q>MAX_Q else 121 if not 0<p<=MAX_PRICE else 0


def valuation(q,p,mm,im):
    s=validate(q,p) or (123 if not mm<=im<=10000 else 0)
    n=ceildiv(q*p,10**6)
    return s,n,ceildiv(n*mm,10000),ceildiv(n*im,10000)


def notional_case(q,p,ceil):
    s=validate(q,p)
    n=ceildiv(q*p,10**6) if ceil else q*p//10**6
    return make_case({"quantity":q,"price":p},digits("notional",n,2),s)


def effective_case(basis,current,leg):
    s=120 if basis>MAX_Q else 122 if not MIN_A<=current<=ADL_ONE or not MIN_A<=leg<=ADL_ONE else 0
    v=ceildiv(basis*current,leg) if not s else 0
    return make_case({"basis":basis,"current_a":current,"leg_a":leg},digits("quantity",v,2),s)


def margin_case(q,p,mm,im):
    s,n,m,i=valuation(q,p,mm,im)
    return make_case({"quantity":q,"price":p,"maint_bps":mm,"initial_bps":im},
                     digits("notional",n,2)|digits("maint",m,2)|digits("initial",i,2),s)


def funding_case(rate,negative,dt,p,a):
    s=124 if rate>10000 else 103 if negative>1 else 121 if not 0<p<=MAX_PRICE else 122 if not MIN_A<=a<=ADL_ONE else 0
    v=(-1 if negative else 1)*rate*dt*p*a//10**9 if not s else 0
    return make_case({"rate_abs":rate,"negative":negative,"dt":dt,"price":p,"side_a":a},signed_digits("delta",v),s)


def portfolio_case(capital,fee,penalty,lag,legs):
    inp={"capital":capital,"fee_debt":fee,"equity_penalty":penalty,"lag_penalty":lag}
    gross_n=0; gross_m=lag; gross_i=lag; deductions=fee+penalty; status=0
    for i,(q,p,mm,im,loss) in enumerate(legs):
        inp.update({f"leg{i}_{k}":v for k,v in zip(("quantity","price","maint_bps","initial_bps","loss"),(q,p,mm,im,loss))})
        s,n,m,ini=valuation(q,p,mm,im)
        status=status or s
        gross_n+=n;gross_m+=m;gross_i+=ini;deductions+=loss
    # An independent aggregate reference, with two-sided equity operands.
    out=digits("gross_notional",gross_n,2)|digits("gross_maint",gross_m,2)|digits("gross_initial",gross_i,2)|digits("deductions",deductions,2)|{"capital_copy":capital}
    return make_case(inp,out,status)


def vectors(rng,samples):
    q_edges=(0,1,2,999999,10**6,10**6+1,MAX_Q-1,MAX_Q,MAX_Q+1)
    p_edges=(0,1,2,999999,10**6,MAX_PRICE-1,MAX_PRICE,MAX_PRICE+1)
    a_edges=(0,MIN_A-1,MIN_A,MIN_A+1,ADL_ONE-1,ADL_ONE,ADL_ONE+1)
    rates=(0,1,9999,10000,10001)
    dates=(0,1,2,100,1<<32,MASK)
    nots=list(itertools.product(q_edges,p_edges))
    effs=list(itertools.product(q_edges,a_edges,a_edges))
    margins=list(itertools.product((0,1,10**6+1,MAX_Q,MAX_Q+1),(1,10**6-1,MAX_PRICE,MAX_PRICE+1),((0,0),(1,1),(0,10000),(25,100),(9999,10000),(10000,9999),(10000,10001))))
    margins=[(q,p,mm,im) for q,p,(mm,im) in margins]
    funds=list(itertools.product(rates,(0,1),dates,(1,MAX_PRICE),(MIN_A,ADL_ONE)))
    funds.extend([(1,2,1,1,MIN_A),(1,0,1,0,MIN_A),(0,0,1,1,0),
                  (1,1,1,123456789,MIN_A+1),(1,0,1,123456789,MIN_A+1)])
    portfolios=[(0,0,0,0,[(0,1,0,0,0)]*4),
                (MASK,MASK,MASK,MASK,[(MAX_Q,MAX_PRICE,10000,10000,MASK)]*4),
                (1000,20,3,1,[(i+1,999999,25,100,10-i) for i in range(4)])]
    portfolios.append((0,0,0,0,[(1,MAX_PRICE,1,2,0)]*3+[(MAX_Q+1,1,1,2,0)]))
    for _ in range(samples):
        q=rng.randrange(MAX_Q+1);p=rng.randrange(1,MAX_PRICE+1)
        im=rng.randrange(10001);mm=rng.randrange(im+1)
        nots.append((q,p))
        effs.append((q,rng.randrange(MIN_A,ADL_ONE+1),rng.randrange(MIN_A,ADL_ONE+1)))
        margins.append((q,p,mm,im))
        funds.append((rng.randrange(10001),rng.randrange(2),rng.getrandbits(64),p,rng.randrange(MIN_A,ADL_ONE+1)))
        legs=[]
        for i in range(4):
            im=rng.randrange(10001)
            legs.append((rng.randrange(MAX_Q+1),rng.randrange(1,MAX_PRICE+1),
                        rng.randrange(im+1),im,rng.getrandbits(64)))
        portfolios.append(tuple(rng.getrandbits(64) for _ in range(4))+(legs,))
    return {
        "trade_notional":[notional_case(q,p,False) for q,p in unique(nots)],
        "risk_notional":[notional_case(q,p,True) for q,p in unique(nots)],
        "effective_quantity":[effective_case(*v) for v in unique(effs)],
        "notional_margin":[margin_case(*v) for v in unique(margins)],
        "funding_index_delta":[funding_case(*v) for v in unique(funds)],
        "portfolio_valuation4":[portfolio_case(*v) for v in portfolios],
    }


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=180)
    cli.add_argument("--seed",type=int,default=20261227)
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
    kernels=vectors(random.Random(args.seed),args.samples)
    if args.only and not set(args.only)<=kernels.keys():cli.error("unknown kernel")
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,
            "measurement":"local simulator instruction count, not actual SVM CU","kernels":{}}
    for name,cases in kernels.items():
        if args.only and name not in args.only:continue
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
        elf,_=c.build()
        errors=collections.Counter();steps=[]
        for i,case in enumerate(cases):
            try:out=simulate(c,elf,case)
            except Exception as exc:raise RuntimeError(f"{name}: case {i}: {case['inputs']}") from exc
            if out["status"]:errors[str(out["status"])]+=1
            else:steps.append(out["local_cu"])
            if i%100==99:print(f"{name}: {i+1} cases replayed",file=sys.stderr,flush=True)
        report["kernels"][name]={"passed":len(cases),"accepted":len(steps),
            "expected_rejections":dict(sorted(errors.items())),
            "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),
            "accepted_local_steps_min":min(steps),"accepted_local_steps_mean":round(statistics.mean(steps),3),
            "accepted_local_steps_max":max(steps)}
        print(f"{name}: {len(cases)} passed",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

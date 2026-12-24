"""Independent Python integer oracle for synthetic credit/stock formulas."""
import argparse
import collections
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler,digits,make_case

U=(1<<128)-1
R=10**12
S=10**6
# Independent schema and constants, not imported from generators.
CREDIT_FIELDS=("claim","exact","fresh","pledged","insurance","valid","impaired")
FACTORS=("maturity","oracle","dual_price","thin_market","lock_factor","pending_loss","recovery","leg_cap")
CLASSES=("capital","insurance","backing_principal","provider_earnings","cancel_escrow",
         "obligation_escrow","close_staged","resolved_escrow","explicit_loss_reserve",
         "rounding_residue","fee_payable","surplus")


def credit_case(claim,exact,fresh,pledged,insurance,valid,impaired,zero):
    inp={}
    for k,v in zip(CREDIT_FIELDS,(claim,exact,fresh,pledged,insurance,valid,impaired)):
        inp.update(digits(k,v,2))
    inp["zero_claim_proven"]=zero
    out=digits("available",0,2)|digits("unliened",0,2)|{"rate":0}
    available=fresh-pledged+insurance-valid-impaired
    unliened=max(0,claim-pledged-valid)
    if zero>1:status=103
    elif exact>claim:status=142
    elif pledged>fresh or valid+impaired>insurance:status=140
    elif available>U:status=141
    else:
        status=0
        if claim==0:rate=R if zero else 0
        elif available==0:rate=0
        elif available>=unliened:rate=R
        else:rate=available*R//unliened
        assert 0<=rate<=R and (not claim or not unliened or rate*unliened<=available*R or available>=unliened)
        out=digits("available",available,2)|digits("unliened",unliened,2)|{"rate":rate}
    return make_case(inp,out,status)


def soft_case(positive,factors,rate):
    inp=digits("positive",positive,2)|dict(zip(FACTORS,factors))|{"rate":rate}
    s=143 if rate>R else 144 if max(factors)>S else 0
    minimum=min(factors)
    local=positive*minimum//S if not s else 0
    soft=local*rate//R if not s else 0
    if not s:assert 0<=soft<=local<=positive
    out={"factor":minimum}|digits("local_value",local,2)|digits("soft_value",soft,2)
    return make_case(inp,out,s)


def stock_case(vault,classes):
    inp=digits("vault",vault,2)
    for k,v in zip(CLASSES,classes):inp.update(digits(k,v,2))
    residual=vault-sum(classes)
    return make_case(inp,digits("junior",max(0,residual),2),145 if residual<0 else 0)


def vectors(rng,samples):
    credit=[
      (0,0,0,0,0,0,0,0),(0,0,0,0,0,0,0,1),(0,1,0,0,0,0,0,1),
      (1,1,0,0,0,0,0,0),(1,1,1,0,0,0,0,0),
      (3,0,1,0,0,0,0,0),(3,0,2,0,0,0,0,0),
      (100,10,100,50,25,10,5,0),(100,10,100,100,20,20,0,0),
      (100,0,0,1,0,0,0,0),(100,0,0,0,0,1,0,0),
      (100,0,0,0,10,5,6,0),(100,0,0,0,0,0,0,2),
      (U,U,U,0,0,0,0,0),(U,0,U-1,0,0,0,0,0),
      (U,0,U,0,U,0,0,0),(U,0,U,U,U,U,0,0),
      (U,0,U,U-1,U,U-2,1,0),
    ]
    # Cover normalization across all 128-bit limb widths and near rounding edges.
    for bits in (1,2,31,32,33,63,64,65,95,96,97,127,128):
        d=min(U,(1<<bits)-1)
        for a in (0,1,d//2,max(0,d-1),d):
            credit.append((d,d,a,0,0,0,0,0))
    soft=[]
    for p in (0,1,S-1,S,S+1,R-1,R,(1<<64)-1,1<<64,U):
        for f in (0,1,S-1,S):
            for rate in (0,1,R-1,R):
                soft.append((p,[f]+[S]*7,rate))
    soft.extend([(1,[S+1]*8,R),(U,[S]*8,R+1)])
    stock=[(0,[0]*12),(U,[0]*12),(0,[1]+[0]*11),(U,[U]+[0]*11),(U,[U]*12),
           (100,[3]*12),(36,[3]*12),(35,[3]*12)]
    for ix in range(12):
        classes=[0]*12;classes[ix]=U
        stock.append((U,classes));stock.append((U-1,classes))
    for i in range(samples):
        claim=rng.getrandbits(128);exact=rng.randrange(claim+1)
        # Random widths vary; independent valid amounts plus separate invalid
        # fixtures. Amounts are arbitrary integers, no production records.
        fresh=rng.getrandbits(rng.randrange(1,129));insurance=rng.getrandbits(rng.randrange(1,129))
        pledged=rng.randrange(fresh+1);valid=rng.randrange(insurance+1)
        impaired=rng.randrange(insurance-valid+1)
        if i%4==0: exact=claim
        if i%11==0:pledged=fresh+1
        if i%13==0:valid=insurance+1
        if i%7==0:
            claim=rng.getrandbits(128);exact=0;fresh=rng.randrange(claim+1);pledged=insurance=valid=impaired=0
        credit.append((claim,exact,fresh,pledged,insurance,valid,impaired,0))
        f=[rng.randrange(S+1) for _ in FACTORS]
        if i%9==0:f[i%8]=S+1
        soft.append((rng.getrandbits(128),f,rng.randrange(R+1)))
        vault=rng.getrandbits(128);left=vault;parts=[]
        for _ in CLASSES:
            v=rng.randrange(left+1);parts.append(v);left-=v
        rng.shuffle(parts)
        if i%5==0:vault=max(0,sum(parts)-1)
        stock.append((vault,parts))
    return {"source_credit_rate_math":[credit_case(*x) for x in credit],
            "soft_credit_math":[soft_case(*x) for x in soft],
            "quote_stock_reconcile_math":[stock_case(*x) for x in stock]}


def main():
    p=argparse.ArgumentParser();p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--samples",type=int,default=160);p.add_argument("--seed",type=int,default=20270104)
    args=p.parse_args()
    if not 1<=args.samples<=10000:p.error("sample range")
    comp=args.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,"measurement":"local simulator instruction count","kernels":{}}
    for name,cases in vectors(random.Random(args.seed),args.samples).items():
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
        accepted=[];errors=collections.Counter()
        for i,case in enumerate(cases):
            try:out=simulate(c,elf,case)
            except Exception as exc:raise RuntimeError(f"{name}: fixture {i}") from exc
            if out["status"]:errors[str(out["status"])]+=1
            else:accepted.append(out["local_cu"])
            if (i+1)%100==0:print(f"{name}: {i+1} passed",file=sys.stderr,flush=True)
        report["kernels"][name]={"passed":len(cases),"accepted":len(accepted),
            "expected_rejections":dict(sorted(errors.items())),"elf_bytes":len(elf),
            "elf_sha256":hashlib.sha256(elf).hexdigest(),"accepted_local_steps_min":min(accepted),
            "accepted_local_steps_mean":round(statistics.mean(accepted),3),"accepted_local_steps_max":max(accepted)}
        print(f"{name}: {len(cases)} passed",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()

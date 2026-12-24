"""Reference replay of versioned synthetic state records and state sequences.

The oracle uses Python big integers. The state propagated to subsequent calls
is read from the *executed* Rootbit simulator, never from the oracle.
"""
import argparse
import collections
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler
sys.path.insert(0,str(ROOT/"tools"))
from state_layouts import (ASSET_FUNDING,LOSS_CARRY,MARKET,PORTFOLIO,WORD_MAX,U128_MAX,
                           I128_MIN,I128_MAX,encode,decode,words,value,layout_manifest)

MAX_PRICE=10**12
MAX_Q=10**14
MIN_A=10**14
MAX_A=10**15
DEN=10**21


def ceildiv(n,d):return -(-n//d)


def asset(slot=0,price=1,a_long=MAX_A,a_short=MAX_A,f_long=0,f_short=0,version=1):
    return dict(version=version,last_slot=slot,price=price,a_long=a_long,a_short=a_short)|words("f_long",f_long,True)|words("f_short",f_short,True)


def loss(weight=1,snapshot=0,rem=0,total=0,version=1):
    return dict(version=version)|words("weight",weight)|words("b_snap",snapshot)|words("b_rem",rem)|words("cumulative",total)


def fund_input(slot,price,rate,neg):return dict(now_slot=slot,price=price,rate_abs=rate,rate_negative=neg)


def fund_ref(book,inputs):
    slot,p,rate,neg=(inputs[k] for k in ("now_slot","price","rate_abs","rate_negative"))
    if book["version"]!=1:return 130,book
    if slot<book["last_slot"]:return 131,book
    if rate>10000:return 124,book
    if neg>1:return 103,book
    if not 0<p<=MAX_PRICE or not 0<book["price"]<=MAX_PRICE:return 121,book
    for side in ("long","short"):
        if not MIN_A<=book["a_"+side]<=MAX_A:return 122,book
        if value(book,"f_"+side,True)==I128_MIN:return 110,book
    dt=slot-book["last_slot"]
    direction=-1 if neg else 1
    out=dict(book)
    for side,sgn in (("long",-direction),("short",direction)):
        delta=(sgn*rate*dt*p*book["a_"+side])//10**9
        f=value(book,"f_"+side,True)+delta
        if not I128_MIN<f<=I128_MAX:return 110,book
        out.update(words("f_"+side,f,True))
    out.update(last_slot=slot,price=p)
    return 0,out


def loss_ref(book,inputs):
    if book["version"]!=1:return 130,book
    rem=value(book,"b_rem")
    if rem>=DEN:return 132,book
    target=value(inputs,"target")
    if target<value(book,"b_snap"):return 131,book
    n=value(book,"weight")*(target-value(book,"b_snap"))+rem
    q,r=divmod(n,DEN)
    total=value(book,"cumulative")+q
    if total>U128_MAX:return 108,book
    return 0,book|words("b_snap",target)|words("b_rem",r)|words("cumulative",total)


def portfolio(rng):
    m={"version":1,"sequence":rng.getrandbits(64),"lag_penalty":rng.getrandbits(64)}
    b={"version":1,"capital":rng.getrandbits(64),"fee_debt":rng.getrandbits(64),
       "equity_penalty":rng.getrandbits(64)}
    for i in range(4):
        im=rng.randrange(10001)
        m.update({f"m{i}_{k}":v for k,v in zip(("price","a_long","a_short","maint_bps","initial_bps"),
            (rng.randrange(1,MAX_PRICE+1),rng.randrange(MIN_A,MAX_A+1),rng.randrange(MIN_A,MAX_A+1),rng.randrange(im+1),im))})
        # Make most legal even at the largest index ratio.
        b.update({f"l{i}_{k}":v for k,v in zip(("basis","short","a_basis","loss"),
            (rng.randrange(0,MAX_Q//10+1),rng.randrange(2),rng.randrange(MIN_A,MAX_A+1),rng.getrandbits(64)))})
    for k in PORTFOLIO:
        if k not in b:b[k]=rng.getrandbits(64)
    return m,b


def portfolio_ref(m,b):
    if m["version"]!=1 or b["version"]!=1:return 130,b
    n=0;mm=m["lag_penalty"];im=mm;ded=b["fee_debt"]+b["equity_penalty"]
    for i in range(4):
        p,al,ash,mb,ib=(m[f"m{i}_{k}"] for k in ("price","a_long","a_short","maint_bps","initial_bps"))
        basis,short,ab,loss=(b[f"l{i}_{k}"] for k in ("basis","short","a_basis","loss"))
        if not 0<p<=MAX_PRICE:return 121,b
        if not MIN_A<=al<=MAX_A or not MIN_A<=ash<=MAX_A:return 122,b
        if not mb<=ib<=10000:return 123,b
        if basis>MAX_Q:return 120,b
        if short>1:return 103,b
        if not MIN_A<=ab<=MAX_A:return 122,b
        eff=ceildiv(basis*(ash if short else al),ab)
        if eff>MAX_Q:return 120,b
        notional=ceildiv(eff*p,10**6)
        n+=notional;mm+=ceildiv(notional*mb,10000);im+=ceildiv(notional*ib,10000);ded+=loss
    return 0,b|{"observed_sequence":m["sequence"]}|words("gross_notional",n)|words("gross_maint",mm)|words("gross_initial",im)|words("deductions",ded)


def vectors(rng,samples):
    f=[]
    for price in (1,MAX_PRICE):
        for dt in (0,1,10**6,WORD_MAX):
            for rate in (0,1,10000):
                for sign in (0,1):
                    f.append((asset(a_long=MIN_A,a_short=MAX_A),fund_input(dt,price,rate,sign)))
    f += [(asset(version=2),fund_input(1,1,0,0)),(asset(slot=2),fund_input(1,1,1,0)),
          (asset(),fund_input(1,1,10001,0)),(asset(),fund_input(1,1,1,2)),
          (asset(),fund_input(1,0,1,0)),(asset(price=0),fund_input(1,1,1,0)),
          (asset(a_long=0),fund_input(1,1,1,0)),(asset(a_short=MAX_A+1),fund_input(1,1,1,0)),
          (asset(f_long=I128_MIN),fund_input(1,1,1,0)),(asset(f_short=I128_MIN),fund_input(1,1,1,0)),
          (asset(f_short=I128_MAX),fund_input(1,1,1,0)),(asset(f_long=I128_MIN+1),fund_input(1,1,1,0))]
    b=[]
    for w in (0,1,DEN-1,DEN,DEN+1,1<<64,U128_MAX):
        for delta in (0,1,DEN-1,DEN,DEN+1,U128_MAX):
            for rem in (0,DEN-1):b.append((loss(w,0,rem),words("target",delta)))
    b += [(loss(version=2),words("target",0)),(loss(rem=DEN),words("target",0)),
          (loss(snapshot=10),words("target",9)),(loss(weight=DEN,total=U128_MAX),words("target",1))]
    p=[portfolio(rng)]
    m0,b0=p[0]
    for field,v in (("version",0),("m3_price",0),("m3_a_short",0),("m3_maint_bps",10001)):
        p.append((m0|{field:v},b0))
    for field,v in (("version",9),("l3_basis",MAX_Q+1),("l3_short",2),("l3_a_basis",0)):
        p.append((m0,b0|{field:v}))
    p.append((m0|{"m3_a_long":MAX_A},b0|{"l3_basis":MAX_Q,"l3_short":0,"l3_a_basis":MIN_A}))
    for _ in range(samples):
        slot=rng.randrange(WORD_MAX)
        a=asset(slot=slot,price=rng.randrange(1,MAX_PRICE+1),a_long=rng.randrange(MIN_A,MAX_A+1),
                a_short=rng.randrange(MIN_A,MAX_A+1),f_long=rng.randrange(I128_MIN+1,I128_MAX+1),
                f_short=rng.randrange(I128_MIN+1,I128_MAX+1))
        end=slot+rng.randrange(0,min(WORD_MAX-slot,rng.choice((10**4,10**12,10**18)))+1)
        f.append((a,fund_input(end,rng.randrange(1,MAX_PRICE+1),rng.randrange(10001),rng.randrange(2))))
        snap=rng.getrandbits(rng.randrange(1,129))
        delta=rng.randrange(0,U128_MAX-snap+1) if rng.randrange(3)==0 else rng.randrange(0,min(DEN,U128_MAX-snap)+1)
        b.append((loss(rng.getrandbits(rng.randrange(1,129)),snap,rng.randrange(DEN),rng.getrandbits(rng.randrange(1,129))),words("target",snap+delta)))
        p.append(portfolio(rng))
    return f,b,p


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=160)
    cli.add_argument("--sequence-samples",type=int,default=12)
    cli.add_argument("--seed",type=int,default=20261229)
    args=cli.parse_args()
    if not 1<=args.samples<=10000 or not 1<=args.sequence_samples<=100:cli.error("sample setting out of range")
    compiler=args.compiler.resolve();pin=check_compiler(compiler);sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    rng=random.Random(args.seed)
    f,b,p=vectors(rng,args.samples)
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
            "requested_random_samples":args.samples,"requested_sequence_samples":args.sequence_samples,
            "measurement":"local simulator instruction count, not actual SVM CU",
            "layouts":{k:v for k,v in layout_manifest().items() if k not in ("funding_leg","k_leg")},"kernels":{},"sequences":{}}
    programs={}
    def run(name,accounts,inp,expected,status):
        if name not in programs:
            c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
            elf,_=c.build();programs[name]=(c,elf)
        c,elf=programs[name]
        layouts={"state_funding_accrual":{"book":ASSET_FUNDING},"state_loss_carry":{"book":LOSS_CARRY},
                 "state_portfolio_revalue4":{"market":MARKET,"book":PORTFOLIO}}[name]
        for k,layout in layouts.items():
            # Verify serialized research record relative to actual compiled account fields.
            assert c.p.accounts[k].size==len(layout)*8
            assert {field:off-88 for field,(off,kind) in c.p.accounts[k].fields.items()}=={field:i*8 for i,field in enumerate(layout)}
            assert decode(layout,encode(layout,accounts[k]))==accounts[k]
        check={f"{a}.{k}":v for a,record in expected.items() for k,v in record.items()}
        case={"inputs":inp,"accounts":accounts,"status":status,"expect":check}
        out=simulate(c,elf,case)
        result={a:{k:out["state"][a+"."+k] for k in record} for a,record in accounts.items()}
        for k,layout in layouts.items():assert decode(layout,encode(layout,result[k]))==result[k]
        return out,result
    for name,rows in (("state_funding_accrual",f),("state_loss_carry",b),("state_portfolio_revalue4",p)):
        steps=[];errors=collections.Counter()
        for i,(x,y) in enumerate(rows):
            if name=="state_funding_accrual":
                s,o=fund_ref(x,y);ac={"book":x};expected={"book":o};inp=y
            elif name=="state_loss_carry":
                s,o=loss_ref(x,y);ac={"book":x};expected={"book":o};inp=y
            else:
                s,o=portfolio_ref(x,y);ac={"market":x,"book":y};expected={"market":x,"book":o};inp={}
            try:out,_=run(name,ac,inp,expected,s)
            except Exception as e:raise RuntimeError(f"{name} case {i}: {ac} {inp}") from e
            if s:errors[str(s)]+=1
            else:steps.append(out["local_cu"])
        elf=programs[name][1]
        report["kernels"][name]={"passed":len(rows),"accepted":len(steps),"expected_rejections":dict(sorted(errors.items())),
            "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),"accepted_local_steps_min":min(steps),
            "accepted_local_steps_mean":round(statistics.mean(steps),3),"accepted_local_steps_max":max(steps)}
        print(f"{name}: {len(rows)} standalone cases passed",file=sys.stderr,flush=True)
    # Funding: ten ordered segments, feeding actual before/after bytes.
    for name in ("state_funding_accrual","state_loss_carry","state_portfolio_revalue4"):
        invocations=0;rejections=0
        for j in range(args.sequence_samples):
            if name=="state_funding_accrual":
                initial=asset(a_long=rng.randrange(MIN_A,MAX_A+1),a_short=rng.randrange(MIN_A,MAX_A+1))
                actual=initial.copy();reference=initial.copy()
                for k in range(10):
                    slot=actual["last_slot"]+rng.randrange(1,10**4)
                    inp=fund_input(slot if k!=4 else actual["last_slot"]-1,rng.randrange(1,MAX_PRICE+1),rng.randrange(10001),rng.randrange(2))
                    status,reference=fund_ref(reference,inp)
                    _,r=run(name,{"book":actual},inp,{"book":reference},status)
                    actual=r["book"];invocations+=1;rejections+=bool(status)
                assert actual==reference
            elif name=="state_loss_carry":
                w=rng.randrange(1,10**18);rem=rng.randrange(DEN);initial=loss(w,0,rem)
                actual=initial.copy();reference=initial.copy()
                for k in range(10):
                    target=value(actual,"b_snap")+rng.randrange(1,10**22)
                    if k==4:target=value(actual,"b_snap")-1
                    inp=words("target",target)
                    status,reference=loss_ref(reference,inp)
                    _,r=run(name,{"book":actual},inp,{"book":reference},status)
                    actual=r["book"];invocations+=1;rejections+=bool(status)
                # Segmentation identity: telescoping carried remainder.
                q,r=divmod(w*value(actual,"b_snap")+rem,DEN)
                assert value(actual,"cumulative")==q and value(actual,"b_rem")==r
            else:
                m,actual=portfolio(rng);reference=actual.copy()
                for k in range(10):
                    m=m|{"sequence":k+1,"m0_price":rng.randrange(1,MAX_PRICE+1),"m3_price":0 if k==4 else rng.randrange(1,MAX_PRICE+1)}
                    status,reference=portfolio_ref(m,reference)
                    _,r=run(name,{"market":m,"book":actual},{},{"market":m,"book":reference},status)
                    actual=r["book"];invocations+=1;rejections+=bool(status)
                assert actual==reference
        report["sequences"][name]={"passed":args.sequence_samples,"invocations":invocations,"expected_rejections":rejections}
        print(f"{name}: {args.sequence_samples} state sequences passed ({invocations} calls)",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()

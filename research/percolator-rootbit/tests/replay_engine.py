"""Independent mathematical oracle for the integrated synthetic state engine.

All test records are constructed locally; no live targets or financial actions.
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
from engine_layouts import INDEX_SNAPSHOT,LEG_STATE,PORTFOLIO_STATE,manifest
from state_layouts import encode,decode,words,value,I128_MAX,I128_MIN,U128_MAX,WORD_MAX

MAX_Q=10**14
MIN_A=10**14
MAX_A=10**15
MAX_PRICE=10**12
DEN=10**21


def ceildiv(n,d):return -(-n//d)


def widewords(prefix,n,signed=False):
    if signed:assert -(1<<191)<=n<(1<<191)
    else:assert 0<=n<(1<<192)
    n&=(1<<192)-1
    return {prefix+str(i):(n>>(64*i))&WORD_MAX for i in range(3)}


def widevalue(record,prefix,signed=False):
    v=sum(record[prefix+str(i)]<<(64*i) for i in range(3))
    return v-(1<<192) if signed and v>>191 else v


def snapshot(instance=1,asset_index=0,side=0,sequence=1,price=10**8,a_current=MAX_A,
             maint_bps=50,initial_bps=100,f=0,k=0,b=0):
    return dict(version=1,instance=instance,asset_index=asset_index,side=side,sequence=sequence,
                price=price,a_current=a_current,maint_bps=maint_bps,initial_bps=initial_bps)|(
            words("f_target",f,True)|words("k_target",k,True)|words("b_target",b))


def leg(instance=1,asset_index=0,side=0,sequence=0,basis=10**12,a_basis=MAX_A,weight=10**12,
        f_snap=0,f_cum=0,k_snap=0,k_cum=0,b_snap=0,b_rem=0,b_cum=0):
    rec=dict(version=1,instance=instance,asset_index=asset_index,side=side,sequence=sequence,
             basis=basis,a_basis=a_basis)|words("weight",weight)
    for f,v,s in (("f_snap",f_snap,True),("f_cumulative",f_cum,True),("k_snap",k_snap,True),
                 ("k_cumulative",k_cum,True),("b_snap",b_snap,False),("b_rem",b_rem,False),
                 ("b_cumulative",b_cum,False)):
        rec.update(words(f,v,s))
    return rec|{k:0 for k in LEG_STATE if k not in rec}


def portfolio(instance=1,sequence=0):
    b=dict(version=1,instance=instance,sequence=sequence)
    return b|{k:0 for k in PORTFOLIO_STATE if k not in b}


def leg_ref(m,b,expected_sequence):
    # The written transition is all-or-nothing. Rejects leave the record
    # unchanged; the oracle computes independent big-integer outputs.
    if m["version"]!=1 or b["version"]!=1:return 130,b
    if not b["instance"] or m["instance"]!=b["instance"]:return 150,b
    if b["asset_index"]>=4 or m["asset_index"]!=b["asset_index"]:return 151,b
    if b["side"]>1:return 103,b
    if m["side"]!=b["side"]:return 151,b
    if expected_sequence!=b["sequence"] or m["sequence"]<=b["sequence"]:return 152,b
    if not 0<m["price"]<=MAX_PRICE:return 121,b
    if not MIN_A<=m["a_current"]<=MAX_A:return 122,b
    if not m["maint_bps"]<=m["initial_bps"]<=10000:return 123,b
    if not 0<b["basis"]<=MAX_Q:return 120,b
    if not MIN_A<=b["a_basis"]<=MAX_A:return 122,b
    q=ceildiv(b["basis"]*m["a_current"],b["a_basis"])
    if q>MAX_Q:return 120,b
    n=ceildiv(q*m["price"],10**6)
    den=b["a_basis"]*10**6;basis=b["basis"]
    # F residual is carried; K projection deliberately advances all the
    # way to target. These are the already tested mathematical contracts.
    fs,fc,ft=(value(b,"f_snap",True),value(b,"f_cumulative",True),value(m,"f_target",True))
    if I128_MIN in (fs,fc,ft):return 110,b
    pay=(ft-fs)*basis//den
    ns=fs+ceildiv(pay*den,basis);nc=fc+pay
    if not I128_MIN<ns<=I128_MAX or not I128_MIN<nc<=I128_MAX:return 110,b
    assert 0<=(ft-ns)*basis<den
    ks,kc,kt=(value(b,"k_snap",True),value(b,"k_cumulative",True),value(m,"k_target",True))
    if I128_MIN in (ks,kc,kt):return 110,b
    kn=kc+(kt-ks)*basis//den
    if not I128_MIN<kn<=I128_MAX:return 110,b
    bt=value(m,"b_target");bs=value(b,"b_snap");br=value(b,"b_rem")
    if br>=DEN:return 132,b
    if bt<bs:return 131,b
    bq,rem=divmod(value(b,"weight")*(bt-bs)+br,DEN);bn=value(b,"b_cumulative")+bq
    if bn>U128_MAX:return 108,b
    out=b|{"sequence":m["sequence"]}
    for f,v,s in (("f_snap",ns,True),("f_cumulative",nc,True),("k_snap",kt,True),
                 ("k_cumulative",kn,True),("b_snap",bt,False),("b_rem",rem,False),
                 ("b_cumulative",bn,False),("quantity",q,False),("notional",n,False),
                 ("maintenance",ceildiv(n*m["maint_bps"],10000),False),
                 ("initial",ceildiv(n*m["initial_bps"],10000),False)):
        out.update(words(f,v,s))
    return 0,out


def portfolio_ref(legs,b,expected_sequence,target_sequence):
    if b["version"]!=1:return 130,b
    if not b["instance"]:return 150,b
    if b["sequence"]!=expected_sequence or target_sequence<=b["sequence"]:return 152,b
    for i,l in enumerate(legs):
        if l["version"]!=1:return 130,b
        if l["instance"]!=b["instance"]:return 150,b
        if l["asset_index"]!=i:return 151,b
        if l["side"]>1:return 103,b
        if l["sequence"]!=target_sequence:return 152,b
        if l["basis"]>MAX_Q or value(l,"quantity")>MAX_Q:return 120,b
        if not l["basis"] and any(value(l,k) for k in ("weight","quantity","notional","maintenance","initial","b_rem")):return 159,b
        if I128_MIN in (value(l,"f_cumulative",True),value(l,"k_cumulative",True)):return 110,b
    out=b|{"sequence":target_sequence}
    for f in ("notional","maintenance","initial"):
        v=sum(value(l,f) for l in legs)
        if v>U128_MAX:return 141,b
        out.update(words(f,v))
    for f in ("f_cumulative","k_cumulative","b_cumulative"):
        signed=f!="b_cumulative"
        out.update(widewords(f,sum(value(l,f,signed) for l in legs),signed))
    return 0,out


def leg_case(m,b,seq):
    status,expected=leg_ref(m,b,seq)
    return {"inputs":{"expected_sequence":seq},"accounts":{"market":m,"book":b},"status":status,
            "expect":{f"{name}.{k}":v for name,r in (("market",m),("book",expected)) for k,v in r.items()}}


def portfolio_case(legs,b,seq,target):
    status,expected=portfolio_ref(legs,b,seq,target)
    accounts={f"leg{i}":l for i,l in enumerate(legs)}|{"book":b}
    post=accounts|{"book":expected}
    return {"inputs":{"expected_sequence":seq,"target_sequence":target},"accounts":accounts,"status":status,
            "expect":{f"{name}.{k}":v for name,r in post.items() for k,v in r.items()}}


def fixtures(seed=20270106,samples=64):
    rng=random.Random(seed)
    l0=leg();m0=snapshot(f=10**13,k=-10**13,b=10**21)
    rows=[(m0,l0,0)]
    for field,v in (("version",2),("instance",2),("asset_index",3),("side",1),("sequence",0),
                    ("price",0),("a_current",0),("maint_bps",101),("initial_bps",10001)):
        rows.append((m0|{field:v},l0,0))
    for field,v in (("version",2),("instance",0),("asset_index",4),("side",2),("basis",0),("a_basis",0)):
        rows.append((m0,l0|{field:v},0))
    rows += [(m0,l0,1),(m0|words("f_target",I128_MIN,True),l0,0),
             (m0|words("k_target",I128_MIN,True),l0,0),
             (m0,l0|words("b_rem",DEN),0),
             (m0,l0|words("b_snap",2*DEN),0),
             (m0,l0|words("b_cumulative",U128_MAX),0),
             (m0,l0|words("f_cumulative",I128_MAX,True),0),
             (m0,l0|words("k_cumulative",I128_MIN+1,True),0)]
    for i in range(samples):
        a=rng.randrange(MIN_A,MAX_A+1);basis=rng.randrange(1,MAX_Q//10+1)
        seq=rng.randrange(1,10000);instance=rng.randrange(1,10000);asset=i%4;side=i%2
        fs=rng.randrange(-10**25,10**25);ks=rng.randrange(-10**25,10**25);bs=rng.randrange(10**25)
        b=leg(instance,asset,side,seq,basis,a,rng.getrandbits(64),fs,rng.randrange(-10**20,10**20),
              ks,rng.randrange(-10**20,10**20),bs,rng.randrange(DEN),rng.getrandbits(64))
        m=snapshot(instance,asset,side,seq+1,rng.randrange(1,MAX_PRICE+1),rng.randrange(MIN_A,MAX_A+1),
                   50,100,fs+rng.randrange(-10**25,10**25),ks+rng.randrange(-10**25,10**25),bs+rng.randrange(10**25))
        rows.append((m,b,seq))
    legs=[leg(asset_index=i,sequence=1)|words("notional",i+1)|words("maintenance",i+2)|
          words("initial",i+3)|words("quantity",i+1)|words("f_cumulative",(-1)**i*(i+1),True)|
          words("k_cumulative",(i+1)*10**6,True)|words("b_cumulative",i+1) for i in range(4)]
    port=portfolio();p_rows=[(legs,port,0,1)]
    for field,v in (("version",0),("instance",2),("asset_index",3),("side",2),("sequence",2),("basis",0),("quantity1",1)):
        p_rows.append((legs[:2]+[legs[2]|{field:v}]+legs[3:],port,0,1))
    p_rows += [(legs,port,1,1),(legs,port,0,0),
               (legs[:3]+[legs[3]|words("notional",U128_MAX)],port,0,1)]
    idle=[l|{"basis":0}|{f+str(w):0 for f in ("weight","quantity","notional","maintenance","initial","b_rem") for w in range(2)} for l in legs]
    p_rows += [(idle,port,0,1),(legs[:3]+idle[3:],port,0,1)]
    # Full-width synthetic totals; exercise sign extension and carry.
    for _ in range(samples):
        ls=[l|words("notional",rng.randrange(U128_MAX//4+1))|
            words("maintenance",rng.randrange(U128_MAX//4+1))|words("initial",rng.randrange(U128_MAX//4+1))|
            words("f_cumulative",rng.randrange(I128_MIN+1,I128_MAX+1),True)|
            words("k_cumulative",rng.randrange(I128_MIN+1,I128_MAX+1),True)|
            words("b_cumulative",rng.randrange(U128_MAX+1)) for l in legs]
        p_rows.append((ls,port,0,1))
    return {"state_integrated_leg_refresh":[leg_case(*r) for r in rows],
            "state_integrated_portfolio4":[portfolio_case(*r) for r in p_rows]}


def main():
    cli=argparse.ArgumentParser();cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=64);cli.add_argument("--seed",type=int,default=20270106);a=cli.parse_args()
    comp=a.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    layouts={"state_integrated_leg_refresh":{"market":INDEX_SNAPSHOT,"book":LEG_STATE},
             "state_integrated_portfolio4":{f"leg{i}":LEG_STATE for i in range(4)}|{"book":PORTFOLIO_STATE}}
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":a.seed,"requested_samples":a.samples,
            "measurement":"local simulator instruction count","layouts":manifest(),"kernels":{}}
    for name,cases in fixtures(a.seed,a.samples).items():
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
        for key,layout in layouts[name].items():
            assert c.p.accounts[key].size==len(layout)*8
            assert {k:o-88 for k,(o,_) in c.p.accounts[key].fields.items()}=={f:i*8 for i,f in enumerate(layout)}
        errors=collections.Counter();accepted=[]
        for i,case in enumerate(cases):
            for key,layout in layouts[name].items():assert decode(layout,encode(layout,case["accounts"][key]))==case["accounts"][key]
            try:out=simulate(c,elf,case)
            except Exception as exc:raise RuntimeError(f"{name} fixture {i} status {case['status']}") from exc
            if out["status"]:errors[str(out["status"])]+=1
            else:accepted.append(out["local_cu"])
            if (i+1)%20==0:print(name,i+1,"passed",file=sys.stderr,flush=True)
        report["kernels"][name]={"passed":len(cases),"accepted":len(accepted),"expected_rejections":dict(sorted(errors.items())),
            "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),
            "accepted_local_steps_min":min(accepted),"accepted_local_steps_mean":round(statistics.mean(accepted),3),
            "accepted_local_steps_max":max(accepted)}
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()

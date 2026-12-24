"""Independent oracle for the bounded synthetic observation lifecycle."""
import argparse
import collections
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler
from replay_engine import (leg,snapshot,LEG_STATE,INDEX_SNAPSHOT,MAX_Q,MIN_A,MAX_A,MAX_PRICE,
                           I128_MIN,I128_MAX,WORD_MAX,encode,decode,words,value,ceildiv)
CONTROL=("version","instance","asset_index","side","revision")


def control(b,rev=0):return {k:b[k] for k in ("version","instance","asset_index","side")}|{"revision":rev}


def inactive(instance=1,asset=0,side=0,sequence=0):
    return leg(instance,asset,side,sequence,basis=0,weight=0,a_basis=0)


def state_input(b,c,op,new):
    return dict(expected_revision=c["revision"],expected_sequence=b["sequence"],operation=op,new_basis=new)


def ref(m,b,c,x):
    if any(z["version"]!=1 for z in (m,b,c)):return 130,b,c
    if not b["instance"] or any(z["instance"]!=b["instance"] for z in (m,c)):return 150,b,c
    if b["asset_index"]>=4 or any(z["asset_index"]!=b["asset_index"] for z in (m,c)):return 151,b,c
    if b["side"]>1:return 103,b,c
    if any(z["side"]!=b["side"] for z in (m,c)):return 151,b,c
    if c["revision"]!=x["expected_revision"] or c["revision"]==WORD_MAX:return 152,b,c
    if b["sequence"]!=x["expected_sequence"] or m["sequence"]<b["sequence"]:return 152,b,c
    op=x["operation"];new=x["new_basis"]
    if op>3:return 153,b,c
    if not 0<m["price"]<=MAX_PRICE:return 121,b,c
    if not MIN_A<=m["a_current"]<=MAX_A:return 122,b,c
    if not m["maint_bps"]<=m["initial_bps"]<=10000:return 123,b,c
    if max(new,b["basis"])>MAX_Q:return 120,b,c
    if value(b,"weight")!=b["basis"]:return 159,b,c
    if any(value(b,k,True)==I128_MIN for k in ("f_snap","f_cumulative","k_snap","k_cumulative")) or any(
        value(m,k,True)==I128_MIN for k in ("f_target","k_target")):return 110,b,c
    if value(b,"b_rem"):return 160,b,c
    if b["basis"]==0:
        if any(value(b,k) for k in ("quantity","notional","maintenance","initial")):return 159,b,c
        if op==0:
            if not new:return 120,b,c
        else:
            if op!=3:return 161,b,c
            if new:return 120,b,c
            if m["sequence"]<=b["sequence"]:return 152,b,c
    else:
        if m["sequence"]!=b["sequence"]:return 152,b,c
        if op==1:
            if not new:return 120,b,c
            if new==b["basis"]:return 161,b,c
        else:
            if op!=2:return 161,b,c
            if new:return 120,b,c
        if any(value(b,k+"_snap")!=value(m,k+"_target") for k in ("f","k","b")):return 160,b,c
    out=b|{"basis":new,"a_basis":m["a_current"],"sequence":m["sequence"]}|words("weight",new)
    for k in ("f","k","b"):
        out.update(words(k+"_snap",value(m,k+"_target")))
    n=ceildiv(new*m["price"],10**6)
    for k,v in (("quantity",new),("notional",n),("maintenance",ceildiv(n*m["maint_bps"],10000)),
                ("initial",ceildiv(n*m["initial_bps"],10000))):
        out.update(words(k,v))
    assert all(value(out,f)==value(b,f) for f in ("f_cumulative","k_cumulative","b_cumulative"))
    return 0,out,c|{"revision":c["revision"]+1}


def case(m,b,c,x):
    st,nb,nc=ref(m,b,c,x)
    return {"inputs":x,"accounts":{"market":m,"book":b,"control":c},"status":st,
            "expect":{f"{a}.{k}":v for a,r in (("market",m),("book",nb),("control",nc)) for k,v in r.items()}}


def fixtures(seed=20270110,samples=80):
    rng=random.Random(seed);b=inactive();c=control(b);m=snapshot()
    rows=[(m,b,c,state_input(b,c,0,10**12)),(m,b,c,state_input(b,c,3,0))]
    st,active,ctrl=ref(*rows[0]);assert st==0
    for op in range(5):
        for new in (0,1,active["basis"],MAX_Q,MAX_Q+1):
            rows.append((m,active,ctrl,state_input(active,ctrl,op,new)))
            rows.append((m,b,c,state_input(b,c,op,new)))
    for f,v in (("version",2),("instance",3),("asset_index",3),("side",1),("sequence",0),
                ("price",0),("a_current",0),("maint_bps",200)):
        rows.append((m|{f:v},active,ctrl,state_input(active,ctrl,2,0)))
    rows.extend([(m|words("f_target",1,True),active,ctrl,state_input(active,ctrl,2,0)),
                 (m,active|words("b_rem",1),ctrl,state_input(active,ctrl,2,0)),
                 (m,active|words("weight",0),ctrl,state_input(active,ctrl,2,0)),
                 (m,active,ctrl,state_input(active,ctrl,2,0)|{"expected_revision":0}),
                 (m,active,ctrl,state_input(active,ctrl,2,0)|{"expected_sequence":0})])
    for i in range(samples):
        instance=rng.randrange(1,10**6);j=i%4;side=i%2;seq=rng.randrange(1,10**5)
        base=inactive(instance,j,side,seq-1)|words("f_cumulative",rng.randrange(-10**20,10**20),True)|(
            words("k_cumulative",rng.randrange(-10**20,10**20),True)|words("b_cumulative",rng.getrandbits(128)))
        ctrl=control(base,rng.randrange(10**6));market=snapshot(instance,j,side,seq,rng.randrange(1,MAX_PRICE+1),
            rng.randrange(MIN_A,MAX_A+1),50,100,rng.randrange(-10**22,10**22),rng.randrange(-10**22,10**22),rng.getrandbits(100))
        if i%4==0:rows.append((market,base,ctrl,state_input(base,ctrl,3,0)))
        else:
            new=rng.randrange(1,MAX_Q+1)
            if i%4==1:rows.append((market,base,ctrl,state_input(base,ctrl,0,new)))
            else:
                st,active,ctrl=ref(market,base,ctrl,state_input(base,ctrl,0,new));assert st==0
                op=1 if i%4==2 else 2;nb=(new%MAX_Q)+1 if op==1 else 0
                rows.append((market,active,ctrl,state_input(active,ctrl,op,nb)))
    return [case(*r) for r in rows]


def main():
    p=argparse.ArgumentParser();p.add_argument("--compiler",type=Path,required=True);a=p.parse_args()
    comp=a.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    name="state_synthetic_position_lifecycle";c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
    for k,layout in (("market",INDEX_SNAPSHOT),("book",LEG_STATE),("control",CONTROL)):
        assert c.p.accounts[k].size==len(layout)*8
        assert {f:o-88 for f,(o,_) in c.p.accounts[k].fields.items()}=={f:i*8 for i,f in enumerate(layout)}
    cases=fixtures();errors=collections.Counter();accepted=[]
    for i,x in enumerate(cases):
        try:o=simulate(c,elf,x)
        except Exception as e:raise RuntimeError(f"fixture {i}, status={x['status']}") from e
        if o["status"]:errors[str(o["status"])]+=1
        else:accepted.append(o["local_cu"])
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"seed":20270110,
        "measurement":"local simulator instruction count","layout":{"control_bytes":len(CONTROL)*8,"control_fields":list(CONTROL)},
        "kernels":{name:{"passed":len(cases),"accepted":len(accepted),"expected_rejections":dict(sorted(errors.items())),
        "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),"accepted_local_steps_min":min(accepted),
        "accepted_local_steps_mean":round(statistics.mean(accepted),3),"accepted_local_steps_max":max(accepted)}}},indent=2))

if __name__=="__main__":main()

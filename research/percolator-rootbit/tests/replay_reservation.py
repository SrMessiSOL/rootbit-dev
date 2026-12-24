"""Independent oracle and fixtures for synthetic reservation state transitions."""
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
from state_layouts import encode,decode,WORD_MAX

LAYOUT=("version","instance","sequence","insurance_stock")+tuple(
    f"d{i}_{f}" for i in range(4) for f in ("budget","reserved","valid","impaired"))


def book(stock=1000,instance=1,sequence=0,budgets=(500,500,500,500)):
    return dict(version=1,instance=instance,sequence=sequence,insurance_stock=stock)|{
        f"d{i}_{k}":v for i,limit in enumerate(budgets)
        for k,v in (("budget",limit),("reserved",0),("valid",0),("impaired",0))}


def input_for(b,d,op,amt):return {"instance":b["instance"],"expected_sequence":b["sequence"],
                                   "domain":d,"operation":op,"amount":amt}


def ref(b,x):
    if b["version"]!=1:return 130,b
    if not b["instance"] or x["instance"]!=b["instance"]:return 150,b
    if x["expected_sequence"]!=b["sequence"] or b["sequence"]==WORD_MAX:return 152,b
    if x["domain"]>=4:return 151,b
    if x["operation"]>5:return 153,b
    if x["amount"]==0:return 154,b
    total=0
    for i in range(4):
        p=f"d{i}_";r,v,m,u=(b[p+k] for k in ("reserved","valid","impaired","budget"))
        if r>u:return 155,b
        if v+m>r:return 156,b
        total+=r
    if total>b["insurance_stock"]:return 157,b
    p=f"d{x['domain']}_";r,v,m,u=(b[p+k] for k in ("reserved","valid","impaired","budget"))
    op=x["operation"];a=x["amount"];free=r-v-m
    nr,nv,nm=r,v,m
    if op==0:
        if r+a>u:return 155,b
        if total+a>b["insurance_stock"]:return 157,b
        nr+=a
    elif op==1:
        if a>free:return 158,b
        nr-=a
    elif op==2:
        if a>free:return 158,b
        nv+=a
    elif op==3:
        if a>v:return 158,b
        nv-=a
    elif op==4:
        if a>v:return 158,b
        nv-=a;nm+=a
    else:
        if a>m:return 158,b
        nm-=a;nr-=a
    assert 0<=nv+nm<=nr<=u and total-r+nr<=b["insurance_stock"]
    return 0,b|{"sequence":b["sequence"]+1,p+"reserved":nr,p+"valid":nv,p+"impaired":nm}


def case(b,x):
    status,out=ref(b,x)
    return {"inputs":x,"accounts":{"book":b},"status":status,"expect":{"book."+k:v for k,v in out.items()}}


def fixtures(seed=20270108,samples=160):
    rng=random.Random(seed)
    b=book()|{"d0_reserved":400,"d0_valid":100,"d0_impaired":100,"d1_reserved":400}
    rows=[]
    for op in range(6):
        for amt in (0,1,100,101,200,201,WORD_MAX):
            rows.append((b,input_for(b,0,op,amt)))
    for f,v in (("instance",2),("expected_sequence",1),("domain",4),("operation",6)):
        rows.append((b,input_for(b,0,0,1)|{f:v}))
    for f,v in (("version",0),("instance",0),("sequence",WORD_MAX),("d0_budget",399),
                ("d0_valid",401),("d0_impaired",301),("insurance_stock",799)):
        bad=b|{f:v};rows.append((bad,input_for(bad,0,0,1)))
    huge=book(WORD_MAX,budgets=(WORD_MAX,)*4)|{"d0_reserved":WORD_MAX,"d1_reserved":WORD_MAX}
    rows.append((huge,input_for(huge,0,1,1)))
    for i in range(samples):
        stock=rng.randrange(1,10**10);remaining=stock;parts=[]
        for _ in range(4):
            v=rng.randrange(remaining+1);parts.append(v);remaining-=v
        rng.shuffle(parts)
        b=book(stock,rng.randrange(1,10**9),rng.randrange(10**9),tuple(x+rng.randrange(1,10**9) for x in parts))
        for j,r in enumerate(parts):
            v=rng.randrange(r+1);m=rng.randrange(r-v+1)
            b.update({f"d{j}_reserved":r,f"d{j}_valid":v,f"d{j}_impaired":m})
        op=i%6;d=i%4;r,v,m=(b[f"d{d}_{k}"] for k in ("reserved","valid","impaired"))
        cap=(min(b[f"d{d}_budget"]-r,remaining),r-v-m,r-v-m,v,v,m)[op]
        # Mix deterministic successes and domain-local bounds.
        amt=rng.randrange(1,cap+1) if cap and i%5 else cap+1
        rows.append((b,input_for(b,d,op,amt)))
    return [case(b,x) for b,x in rows]


def histories():
    rng=random.Random(20270109)
    for j in range(8):
        initial=book(10000,instance=j+1,budgets=(2500,)*4)
        # Atom-level, deterministic reversible encumbrance changes. A
        # fixed sequence covers all six operation kinds, no quote flow.
        steps=[]
        for d in range(4):
            amount=rng.randrange(40,100)
            steps.extend([(d,0,amount),(d,2,amount//2),(d,4,amount//4),
                          (d,3,amount//4),(d,5,amount//4),(d,1,amount-amount//2)])
        yield initial,steps


def main():
    p=argparse.ArgumentParser();p.add_argument("--compiler",type=Path,required=True);a=p.parse_args()
    comp=a.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    name="state_reservation_book4";c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
    assert c.p.accounts["book"].size==len(LAYOUT)*8
    assert {k:o-88 for k,(o,_) in c.p.accounts["book"].fields.items()}=={f:i*8 for i,f in enumerate(LAYOUT)}
    errors=collections.Counter();accepted=[];cases=fixtures()
    for i,x in enumerate(cases):
        assert decode(LAYOUT,encode(LAYOUT,x["accounts"]["book"]))==x["accounts"]["book"]
        try:out=simulate(c,elf,x)
        except Exception as exc:raise RuntimeError(f"fixture {i}: {x['status']}") from exc
        if out["status"]:errors[str(out["status"])]+=1
        else:accepted.append(out["local_cu"])
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"seed":20270108,
        "measurement":"local simulator instruction count","layout":{"bytes":len(LAYOUT)*8,"fields":list(LAYOUT)},
        "kernels":{name:{"passed":len(cases),"accepted":len(accepted),"expected_rejections":dict(sorted(errors.items())),
        "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),"accepted_local_steps_min":min(accepted),
        "accepted_local_steps_mean":round(statistics.mean(accepted),3),"accepted_local_steps_max":max(accepted)}}},indent=2))

if __name__=="__main__":main()

"""Export exact deterministic local replay cases as LiteSVM wire fixtures."""
import argparse
import hashlib
import itertools
import json
import random
import sys
from pathlib import Path
import replay as narrow
import replay_wide as wide
import replay_full as full
import replay_signed as signed
import replay_risk as risk
import replay_compact128 as compact
import replay_state as state
import replay_funding_leg as leg
import replay_k_leg as k_leg
import replay_credit as credit
import replay_engine as engine
import replay_reservation as reservation
import replay_lifecycle as lifecycle

ROOT=wide.ROOT


def all_cases():
    # Same ordered fixtures and seeds as the recorded local simulator suites;
    # duplicate invocations in separate suites remain separately labeled.
    rng=random.Random(20261223)
    dc=narrow.div_cases(rng,300)
    for name in ("mul_div_floor","mul_div_ceil","mul_div_floor_rem"):
        yield "narrow",name,(narrow.div_case(name,*v) for v in dc)
    yield "narrow","widening_mul",narrow.mul_cases(rng,300)
    rng=random.Random(20261224);samples=150
    pair256=wide.pairs(256,rng,samples);pair128=wide.pairs(128,rng,samples)
    divs={}
    for n in (4,8):
        width=n*64
        vals=itertools.product(wide.edges(width),[0]+wide.positive_divisors())
        divs[n]=wide.unique(list(vals)+[(rng.getrandbits(width),rng.getrandbits(64)) for _ in range(samples)])
    sv=wide.step_cases(rng,samples)
    for name in ("u256_add","u256_sub","u256_cmp","u256_widening_mul"):
        yield "wide",name,(wide.binary_case(name,*v) for v in pair256)
    yield "wide","widening_mul",(wide.mul128_case(*v,True) for v in pair128)
    yield "wide","widening_mul_radix32",(wide.mul128_case(*v,False) for v in pair128)
    yield "wide","u256_div_u64",(wide.single_div_case(*v,4) for v in divs[4])
    yield "wide","u512_div_u64",(wide.single_div_case(*v,8) for v in divs[8])
    yield "wide","u256_div_step",(wide.step_case(*v) for v in sv)
    rng=random.Random(20261225);dv,ch=full.correction_vectors(rng,500)
    ds,ns,ms=full.full_vectors(rng,80,ch)
    yield "full","u256_div_digit_normalized",(full.normalized_digit_case(*v) for v in dv)
    yield "full","u512_div_u256_normalized",(full.div_case(*v,True) for v in ns)
    yield "full","u512_div_u256",(full.div_case(*v,False) for v in ds)
    yield "full","u256_mul_div_floor_rem",(full.mul_div_case(*v,False) for v in ms)
    yield "full","u256_mul_div_ceil",(full.mul_div_case(*v,True) for v in ms)
    pairs,unaries,ds,ms=signed.vectors(random.Random(20261226),160)
    for name in ("i256_add","i256_sub","i256_cmp"):
        yield "signed",name,(signed.binary_case(name,*v) for v in pairs)
    for name in ("i256_abs_u256","i256_neg"):
        yield "signed",name,(signed.unary_case(name,a) for a in unaries)
    yield "signed","floor_div_signed_conservative",(signed.div_case(*v) for v in ds)
    yield "signed","wide_signed_mul_div_floor",(signed.mul_case(*v) for v in ms)
    for name,cases in risk.vectors(random.Random(20261227),180).items():yield "risk",name,cases
    rng=random.Random(20261228);uv=compact.vectors(rng,160);sv=compact.vectors(rng,160,True)
    for name,kind,pool in (("u128_mul_div_floor_rem","floor",uv),("u128_mul_div_ceil","ceil",uv),("u128_i128_mul_div_floor","signed",sv)):
        yield "compact",name,(compact.expected(kind,*v) for v in pool)
    f,b,p=state.vectors(random.Random(20261229),160)
    def state_rows(rows,ref):
        for book,inp in rows:
            status,out=ref(book,inp)
            yield {"inputs":inp,"accounts":{"book":book},"status":status,"expect":{"book."+k:v for k,v in out.items()}}
    yield "state","state_funding_accrual",state_rows(f,state.fund_ref)
    yield "state","state_loss_carry",state_rows(b,state.loss_ref)
    def port_rows():
        for m,book in p:
            status,out=state.portfolio_ref(m,book)
            yield {"inputs":{},"accounts":{"market":m,"book":book},"status":status,
                   "expect":{f"{a}.{k}":v for a,r in (("market",m),("book",out)) for k,v in r.items()}}
    yield "state","state_portfolio_revalue4",port_rows()
    def leg_rows():
        for book,t in leg.vectors(random.Random(20261230),100):
            status,out=leg.reference(book,t)
            yield {"inputs":leg.words("target",t,True),"accounts":{"book":book},"status":status,
                   "expect":{"book."+k:v for k,v in out.items()}}
    yield "funding_leg","state_funding_leg_carry",leg_rows()
    def k_rows():
        for book,t in k_leg.vectors(random.Random(20270102),100):
            status,out=k_leg.reference(book,t)
            yield {"inputs":k_leg.words("target",t,True),"accounts":{"book":book},"status":status,
                   "expect":{"book."+k:v for k,v in out.items()}}
    yield "k_leg","state_k_leg_projection",k_rows()
    for name,cases in credit.vectors(random.Random(20270104),160).items():
        yield "credit_stock",name,cases
    for name,cases in engine.fixtures().items():
        yield "integrated_engine",name,cases
    yield "reservation_state","state_reservation_book4",reservation.fixtures()
    yield "position_observation_lifecycle","state_synthetic_position_lifecycle",lifecycle.fixtures()



def paired_cases():
    rng=random.Random(20261228);uv=compact.vectors(rng,160);sv=compact.vectors(rng,160,True)
    for name,kind,wide_name,pool in (
        ("u128_mul_div_floor_rem","floor","u256_mul_div_floor_rem",uv),
        ("u128_mul_div_ceil","ceil","u256_mul_div_ceil",uv),
        ("u128_i128_mul_div_floor","signed","wide_signed_mul_div_floor",sv)):
        passing=[v for v in pool if not compact.expected(kind,*v)["status"]]
        selected=random.Random(20261228).sample(passing,12)
        yield "paired-"+kind,name,[compact.expected(kind,*v) for v in selected]
        yield "paired-"+kind,wide_name,[signed.mul_case(*v) if kind=="signed" else full.mul_div_case(*v,kind=="ceil") for v in selected]


def encode(layout,record,size,base,sizes):
    assert set(layout)==set(record),(layout,record)
    b=bytearray(size)
    for k,(off,typ) in layout.items():
        off-=base
        width=sizes[typ]
        b[off:off+width]=record[k].to_bytes(width,"little")
    return bytes(b)


def case_wire(program,case,sizes):
    data=encode(program.inputs,case.get("inputs",{}),program.input_size,0,sizes)
    accounts=bytearray();writes=[]
    for name,a in program.accounts.items():
        b=encode(a.fields,case["accounts"][name],a.size,88,sizes)
        flags=int("signer" in a.flags)+2*int("mut" in a.flags)
        accounts+=bytes([flags])+len(b).to_bytes(2,"little")+b
        if "mut" in a.flags:
            post={k:case["expect"][name+"."+k] for k in a.fields}
            writes.append(encode(a.fields,post,a.size,88,sizes).hex())
    return {"data":data.hex(),"accounts":bytes(accounts).hex(),"status":case.get("status",0),"writes":writes}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--elfs",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--sample",type=int,default=0,help="0 = all cases; positive = sampled per suite/kernel plus every error code")
    p.add_argument("--paired",action="store_true",help="same 12 accepted input vectors per 128/256-bit arithmetic pair")
    a=p.parse_args()
    if a.sample<0:p.error("sample must be nonnegative")
    comp=a.compiler.resolve();wide.check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    manifest=json.loads((a.elfs/"manifest.json").read_text())
    compiled={};counts={}
    with a.output.open("x") as stream:
        for suite,name,iterator in (paired_cases() if a.paired else all_cases()):
            if name not in compiled:
                c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
                elf,_=c.build()
                assert hashlib.sha256(elf).hexdigest()==manifest["kernels"][name]["sha256"]
                assert (a.elfs/(name+".so")).read_bytes()==elf
                compiled[name]=c.p
            cases=list(iterator)
            if a.sample:
                selected=set(random.Random(20270101).sample(range(len(cases)),min(a.sample,len(cases))))
                first={}
                for i,c in enumerate(cases):first.setdefault(c.get("status",0),i)
                selected.update(first.values())
            else:selected=range(len(cases))
            key=suite+"/"+name;counts[key]=0
            for i in sorted(selected):
                row=case_wire(compiled[name],cases[i],SIZES)
                row.update(suite=suite,kernel=name,index=i)
                stream.write(json.dumps(row,separators=(",",":"))+"\n")
                counts[key]+=1
    if not a.paired:assert set(compiled)==set(manifest["kernels"])
    print(json.dumps({"cases":sum(counts.values()),"kernels":len(compiled),"groups":counts},indent=2))


if __name__=="__main__":
    main()

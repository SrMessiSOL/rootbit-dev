"""Exact signed funding snapshot/carry on versioned research records."""
import argparse
import collections
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path
from replay_wide import ROOT, check_compiler
sys.path.insert(0,str(ROOT/"tools"))
from state_layouts import FUNDING_LEG,I128_MIN,I128_MAX,words,value,encode,decode,layout_manifest
from replay_state import MIN_A,MAX_A,MAX_Q,ceildiv


def leg(basis=1,a=MAX_A,snap=0,cumulative=0,version=1):
    return {"version":version,"basis":basis,"a_basis":a}|words("f_snap",snap,True)|words("cumulative",cumulative,True)


def reference(b,target):
    if b["version"]!=1:return 130,b
    if not 0<b["basis"]<=MAX_Q:return 120,b
    if not MIN_A<=b["a_basis"]<=MAX_A:return 122,b
    snap=value(b,"f_snap",True);cum=value(b,"cumulative",True)
    if I128_MIN in (snap,cum,target):return 110,b
    d=b["a_basis"]*10**6
    paid=(target-snap)*b["basis"]//d
    advance=ceildiv(paid*d,b["basis"])
    ns=snap+advance;nc=cum+paid
    if not I128_MIN<ns<=I128_MAX or not I128_MIN<nc<=I128_MAX:return 110,b
    # Source-level carry property: no negative outstanding residual, and
    # remaining fractional value is strictly less than one raw atom.
    assert 0<=(target-ns)*b["basis"]<d
    return 0,b|words("f_snap",ns,True)|words("cumulative",nc,True)


def vectors(rng,samples):
    rows=[]
    for basis,a in ((1,MIN_A),(1,MAX_A),(MAX_Q,MIN_A),(MAX_Q,MAX_A),(99999999999999,MIN_A+1)):
        d=a*10**6
        step=d//basis
        for n in (0,1,-1,step-1,step,step+1,-step+1,-step,-step-1,1<<100,-(1<<100),I128_MAX,I128_MIN+1):
            rows.append((leg(basis,a),n))
    rows += [(leg(version=0),0),(leg(basis=0),0),(leg(basis=MAX_Q+1),0),(leg(a=0),0),
             (leg(snap=I128_MIN),0),(leg(cumulative=I128_MIN),0),(leg(),I128_MIN),
             (leg(basis=MAX_Q,a=MIN_A,cumulative=I128_MAX),10**6),
             (leg(basis=MAX_Q,a=MIN_A,cumulative=I128_MIN+1),-1),
             (leg(basis=1,snap=I128_MIN+1),I128_MAX),
             (leg(basis=1,snap=I128_MAX),I128_MIN+1)]
    for i in range(samples):
        basis=rng.randrange(1,MAX_Q+1)
        a=rng.randrange(MIN_A,MAX_A+1)
        snap=rng.randrange(I128_MIN+1,I128_MAX+1)
        target=rng.randrange(I128_MIN+1,I128_MAX+1)
        if i%3==0:target=max(I128_MIN+1,min(I128_MAX,snap+rng.randrange(-10**12,10**12)))
        cumulative=rng.randrange(I128_MIN+1,I128_MAX+1) if i%5==0 else rng.randrange(-10**20,10**20)
        rows.append((leg(basis,a,snap,cumulative),target))
    return rows


def main():
    cli=argparse.ArgumentParser();cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=100)
    cli.add_argument("--sequence-samples",type=int,default=8)
    cli.add_argument("--seed",type=int,default=20261230)
    args=cli.parse_args()
    if not 1<=args.samples<=10000 or not 1<=args.sequence_samples<=100:cli.error("sample out of range")
    compiler=args.compiler.resolve();pin=check_compiler(compiler);sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    name="state_funding_leg_carry"
    c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
    assert c.p.accounts["book"].size==len(FUNDING_LEG)*8
    assert {k:o-88 for k,(o,_) in c.p.accounts["book"].fields.items()}=={k:i*8 for i,k in enumerate(FUNDING_LEG)}
    def run(b,target,status,expected):
        assert decode(FUNDING_LEG,encode(FUNDING_LEG,b))==b
        case={"inputs":words("target",target,True),"accounts":{"book":b},"status":status,
              "expect":{"book."+k:v for k,v in expected.items()}}
        o=simulate(c,elf,case);r={k:o["state"]["book."+k] for k in FUNDING_LEG}
        assert decode(FUNDING_LEG,encode(FUNDING_LEG,r))==r
        return o,r
    rng=random.Random(args.seed);rows=vectors(rng,args.samples);steps=[];errors=collections.Counter()
    for i,(b,t) in enumerate(rows):
        status,expected=reference(b,t)
        try:o,_=run(b,t,status,expected)
        except Exception as e:raise RuntimeError(f"case {i}: {b}, {t}") from e
        if status:errors[str(status)]+=1
        else:steps.append(o["local_cu"])
        if i%30==29:print(f"{i+1} funding-leg cases replayed",file=sys.stderr,flush=True)
    seq_calls=0;seq_errors=0;exact=0
    for j in range(args.sequence_samples):
        # Half use an exactly divisible D/basis; the others arbitrary basis.
        basis=10**12 if j%2==0 else rng.randrange(1,MAX_Q+1)
        a=MAX_A if j%2==0 else rng.randrange(MIN_A,MAX_A+1)
        actual=leg(basis,a);ref=actual.copy();initial=actual.copy()
        target=0
        for k in range(6):
            target+=rng.randrange(-10**15,10**15)
            t=I128_MIN if k==3 else target
            status,ref=reference(ref,t)
            _,actual=run(actual,t,status,ref)
            seq_calls+=1;seq_errors+=bool(status)
        assert actual==ref
        if (a*10**6)%basis==0:
            s,direct=reference(initial,target);assert s==0
            assert actual==direct
            exact+=1
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
          "requested_random_samples":args.samples,"requested_sequence_samples":args.sequence_samples,
          "measurement":"local simulator instruction count, not actual SVM CU",
          "layout":layout_manifest()["funding_leg"],
          "kernels":{name:{"passed":len(rows),"accepted":len(steps),"expected_rejections":dict(sorted(errors.items())),
          "elf_bytes":len(elf),"elf_sha256":hashlib.sha256(elf).hexdigest(),"accepted_local_steps_min":min(steps),
          "accepted_local_steps_mean":round(statistics.mean(steps),3),"accepted_local_steps_max":max(steps)}},
          "sequences":{"passed":args.sequence_samples,"invocations":seq_calls,"expected_rejections":seq_errors,
                       "exact_divisibility_direct_equivalence":exact}},indent=2))


if __name__=="__main__":main()

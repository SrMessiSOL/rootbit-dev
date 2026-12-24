"""More accepted-domain Rust reference checks on pinned Percolator math.

The original Rust helper runs as an ordinary local host process. The Rootbit
side is compiled independently and can be replayed using actual LiteSVM.
Only common accepted mathematical inputs, no protocol accounts or routes.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from replay_upstream import get_upstream,UPSTREAM_COMMIT
from replay_wide import ROOT,check_compiler,digits
from replay import div_case
from replay_compact128 import expected
from replay_signed import div_case as signed_div_case

MASK128=(1<<128)-1


def oracle_line(op,a,b,d):
    return op+" "+" ".join(str(x) for name,v in (("a",a),("b",b),("d",d)) for x in digits(name,v,4).values())


def fixtures(seed,samples):
    rng=random.Random(seed)
    for _ in range(samples):
        # Native u64 products fit U128 independent of denominator.
        a,b,d=rng.getrandbits(64),rng.getrandbits(64),rng.getrandbits(64) or 1
        for ceil in (False,True):
            name="mul_div_ceil" if ceil else "mul_div_floor"
            yield name,div_case(name,a,b,d),oracle_line("native_ceil" if ceil else "native_floor",a,b,d),("quotient__rb17lo","quotient__rb17hi")
        # By construction a < d, hence unsigned wide quotient fits U128.
        d=rng.getrandbits(128) or 1;a=rng.randrange(d);b=rng.getrandbits(128)
        yield "u128_mul_div_floor_rem",expected("floor",a,b,d),oracle_line("wide_floor128",a,b,d),("q0","q1")
        # Ordinary signed I128 range, including both signs and fractions.
        n=rng.randrange(-(1<<120),1<<120);d=rng.getrandbits(120) or 1
        yield "floor_div_signed_conservative",signed_div_case(n,d),oracle_line("signed_floor128",n&MASK128,0,d),("q0","q1")
        # Explicitly bounded K pair (arithmetic only). Raw I128 values are
        # not actual market state, and the difference fits I128.
        basis=rng.randrange(1,10**14+1);den=rng.randrange(10**18,10**21+1)
        k0=rng.randrange(-10**24,10**24);k1=rng.randrange(-10**24,10**24)
        packed=(k0&MASK128)|((k1&MASK128)<<128)
        yield "u128_i128_mul_div_floor",expected("signed",basis,k1-k0,den),oracle_line("k_pair128",basis,packed,den),("q0","q1")


def main():
    p=argparse.ArgumentParser();p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--percolator-wide-math",type=Path,required=True)
    p.add_argument("--samples",type=int,default=160);p.add_argument("--seed",type=int,default=20270102)
    p.add_argument("--svm-dir",type=Path);p.add_argument("--elfs",type=Path)
    args=p.parse_args()
    if not 1<=args.samples<=1000 or bool(args.svm_dir)!=bool(args.elfs):p.error("invalid sample or runtime paths")
    compiler=args.compiler.resolve();pin=check_compiler(compiler);upstream=get_upstream(args.percolator_wide_math)
    sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    from rb.dev import simulate
    from export_litesvm import case_wire
    fixtures_now=list(fixtures(args.seed,args.samples))
    assert all(not case.get("status",0) for _,case,_,_ in fixtures_now)
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/"oracle"
        subprocess.run(["rustc","--edition=2021","-O","-C","overflow-checks=yes",str(ROOT/"tests/upstream_oracle.rs"),
                        "-o",str(exe)],check=True,timeout=180,env={**os.environ,"PERCOLATOR_WIDE_MATH":str(upstream)})
        oracle=subprocess.run([str(exe)],input="\n".join(x[2] for x in fixtures_now)+"\n",text=True,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,check=True,timeout=180)
    lines=oracle.stdout.splitlines()
    assert len(lines)==len(fixtures_now)
    bridge=None
    if args.svm_dir:
        bridge=subprocess.Popen(["node",str(ROOT/"tests/litesvm_bridge.cjs"),str(args.svm_dir),str(args.elfs)],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    programs={};counts={}
    try:
        for (name,case,_,fields),line in zip(fixtures_now,lines):
            if name not in programs:
                c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
                if bridge:assert elf==(args.elfs/(name+".so")).read_bytes()
                programs[name]=(c,elf)
            c,elf=programs[name]
            # The oracle compares the selected Rust helper output. The
            # independently calculated full state is still checked by both simulators.
            parsed=line.split();assert parsed[0]=="ok"
            out=simulate(c,elf,case)
            assert [int(x) for x in parsed[1:]]==[out["state"]["result."+k] for k in fields]
            if bridge:
                row=case_wire(c.p,case,SIZES)|{"kernel":name}
                bridge.stdin.write(json.dumps(row,separators=(",",":"))+"\n");bridge.stdin.flush()
                line=bridge.stdout.readline();assert line
                result=json.loads(line);assert result["ok"] and result["writes"]==row["writes"]
            counts[name]=counts.get(name,0)+1
    finally:
        if bridge:
            bridge.stdin.close();assert bridge.wait(timeout=30)==0
    print(json.dumps({"rootbit":__version__,"compiler_commit":pin["commit"],"percolator_commit":UPSTREAM_COMMIT,
        "seed":args.seed,"requested_samples":args.samples,"runtime":"LiteSVM 0.18.1 and local simulator" if args.svm_dir else "local simulator",
        "common_accepted_domain":True,"cases":counts,"total":sum(counts.values())},indent=2))
if __name__=="__main__":main()

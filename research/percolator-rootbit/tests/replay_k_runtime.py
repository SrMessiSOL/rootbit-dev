"""Feed actual LiteSVM K projection outputs into the next synthetic call."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path
from replay_wide import ROOT, check_compiler
from replay_k_leg import leg, reference, K_LEG, words, value, encode, decode
from replay_state import MAX_A, MAX_Q, MIN_A
from export_litesvm import case_wire


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--svm-dir",type=Path,required=True)
    cli.add_argument("--elfs",type=Path,required=True)
    args=cli.parse_args()
    compiler=args.compiler.resolve();pin=check_compiler(compiler);sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    name="state_k_leg_projection"
    c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
    assert elf==(args.elfs/(name+".so")).read_bytes()
    proc=subprocess.Popen(["node",str(ROOT/"tests/litesvm_bridge.cjs"),str(args.svm_dir),str(args.elfs)],
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=1)
    seed=20270103;rng=random.Random(seed);histories=[]
    try:
        for j in range(8):
            basis=10**12 if j%2==0 else rng.randrange(1,MAX_Q+1)
            a=MAX_A if j%2==0 else rng.randrange(MIN_A,MAX_A+1)
            step=(a*10**6)//basis if j%2==0 else 1
            actual=leg(basis,a);ref=actual.copy();target=0;total_cu=0
            for _ in range(8):
                target+=step*rng.randrange(-10**8,10**8)
                status,expected=reference(ref,target);assert status==0
                case={"inputs":words("target",target,True),"accounts":{"book":actual},"status":0,
                      "expect":{"book."+k:v for k,v in expected.items()}}
                row=case_wire(c.p,case,SIZES)|{"kernel":name}
                proc.stdin.write(json.dumps(row,separators=(",",":"))+"\n");proc.stdin.flush()
                line=proc.stdout.readline();assert line,"LiteSVM bridge terminated"
                out=json.loads(line);assert out["ok"] and out["writes"]==row["writes"]
                assert type(out["cu"]) is int and out["cu"]>0
                total_cu+=out["cu"]
                actual=decode(K_LEG,bytes.fromhex(out["writes"][0]))
                ref=expected
                assert actual==ref
            if j%2==0:
                assert reference(leg(basis,a),target)==(0,actual)
            histories.append({"history":j,"calls":8,"cu_total":total_cu,
                              "exact_divisibility":j%2==0,
                              "final_sha256":hashlib.sha256(encode(K_LEG,actual)).hexdigest()})
    finally:
        proc.stdin.close();assert proc.wait(timeout=30)==0
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],
                      "runtime":"LiteSVM 0.18.1","seed":seed,"histories":histories,
                      "passed":len(histories),"runtime_calls":sum(h["calls"] for h in histories),
                      "scope":"synthetic mathematical projection, no token settlement"},indent=2))

if __name__=="__main__":main()

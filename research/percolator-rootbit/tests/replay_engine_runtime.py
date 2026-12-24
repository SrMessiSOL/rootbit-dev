"""Run integrated state histories and compare atomic leg output to separate kernels."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler
from replay_engine import (leg,snapshot,portfolio,leg_case,portfolio_case,leg_ref,portfolio_ref,
                           value,words,encode,decode,LEG_STATE,PORTFOLIO_STATE,MIN_A,MAX_A)
from replay_funding_leg import reference as f_ref
from replay_k_leg import reference as k_ref
from replay_state import loss_ref
from export_litesvm import case_wire


def main():
    cli=argparse.ArgumentParser();cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--svm-dir",type=Path,required=True);cli.add_argument("--elfs",type=Path,required=True);a=cli.parse_args()
    comp=a.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    names=("state_integrated_leg_refresh","state_integrated_portfolio4",
           "state_funding_leg_carry","state_k_leg_projection","state_loss_carry")
    programs={}
    for name in names:
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
        assert elf==(a.elfs/(name+".so")).read_bytes()
        programs[name]=c.p
    proc=subprocess.Popen(["node",str(ROOT/"tests/litesvm_bridge.cjs"),str(a.svm_dir),str(a.elfs)],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    counts={n:0 for n in names};rejects={n:0 for n in names};cus={n:0 for n in names}
    def run(name,case):
        program=programs[name];row=case_wire(program,case,SIZES)|{"kernel":name}
        proc.stdin.write(json.dumps(row,separators=(",",":"))+"\n");proc.stdin.flush()
        line=proc.stdout.readline();assert line,"runtime bridge terminated";ret=json.loads(line)
        counts[name]+=1
        if case["status"]:
            assert not ret["ok"] and ret["error"]==f"InstructionError(0, Custom({case['status']}))",ret
            rejects[name]+=1
            return None,None
        assert ret["ok"] and ret["writes"]==row["writes"]
        assert len(ret["writes"])==1 and type(ret["cu"]) is int and ret["cu"]>0
        cus[name]+=ret["cu"];raw=bytes.fromhex(ret["writes"][0])
        obj={k:int.from_bytes(raw[o-88:o-88+SIZES[t]],"little") for k,(o,t) in program.accounts["book"].fields.items()}
        return obj,raw
    def compare(before,m,after):
        for letter,name,reference in (("f","state_funding_leg_carry",f_ref),("k","state_k_leg_projection",k_ref)):
            standalone={"version":1,"basis":before["basis"],"a_basis":before["a_basis"]}|(
                words(letter+"_snap",value(before,letter+"_snap",True),True)|
                words("cumulative",value(before,letter+"_cumulative",True),True))
            t=value(m,letter+"_target",True);status,expected=reference(standalone,t);assert status==0
            independent,_=run(name,{"accounts":{"book":standalone},"inputs":words("target",t,True),
                                    "status":status,"expect":{"book."+k:v for k,v in expected.items()}})
            assert value(independent,letter+"_snap",True)==value(after,letter+"_snap",True)
            assert value(independent,"cumulative",True)==value(after,letter+"_cumulative",True)
        standalone={"version":1}|words("weight",value(before,"weight"))|words("b_snap",value(before,"b_snap"))|(
            words("b_rem",value(before,"b_rem"))|words("cumulative",value(before,"b_cumulative")))
        inp=words("target",value(m,"b_target"));status,expected=loss_ref(standalone,inp);assert status==0
        independent,_=run("state_loss_carry",{"accounts":{"book":standalone},"inputs":inp,"status":status,
                                            "expect":{"book."+k:v for k,v in expected.items()}})
        assert value(independent,"b_snap")==value(after,"b_snap")
        assert value(independent,"b_rem")==value(after,"b_rem")
        assert value(independent,"cumulative")==value(after,"b_cumulative")
    seed=20270107;rng=random.Random(seed);histories=[]
    try:
        for j in range(8):
            instance=j+1
            actual=[leg(instance,i,i%2,basis=(i+1)*10**11,a_basis=rng.randrange(MIN_A,MAX_A+1),
                        weight=(i+1)*10**13) for i in range(4)]
            ref=[dict(x) for x in actual];book=portfolio(instance);book_ref=dict(book)
            f=[0]*4;k=[0]*4;b=[0]*4;digest=hashlib.sha256();comparisons=0
            for epoch in range(1,6):
                before_epoch=[dict(x) for x in actual]
                for i in range(4):
                    f[i]+=rng.randrange(-10**22,10**22);k[i]+=rng.randrange(-10**22,10**22);b[i]+=rng.randrange(10**21)
                    m=snapshot(instance,i,i%2,epoch,rng.randrange(1,10**10),rng.randrange(MIN_A,MAX_A+1),
                               50,100,f[i],k[i],b[i])
                    status,expected=leg_ref(m,ref[i],ref[i]["sequence"]);assert status==0
                    got,raw=run("state_integrated_leg_refresh",leg_case(m,actual[i],actual[i]["sequence"]))
                    assert got==expected and decode(LEG_STATE,raw)==got
                    if epoch==1:
                        compare(actual[i],m,got);comparisons+=1
                    actual[i]=got;ref[i]=expected;digest.update(raw)
                if epoch==3:
                    # Explicit expected rejection of a mixed-epoch aggregate.
                    unchanged=actual[:3]+[before_epoch[3]]
                    case=portfolio_case(unchanged,book,book["sequence"],epoch)
                    assert case["status"]==152
                    run("state_integrated_portfolio4",case)
                    # The API exposes the error only. Continue from the
                    # previously accepted bytes; do not claim observed rollback.
                status,expected=portfolio_ref(ref,book_ref,book_ref["sequence"],epoch);assert status==0
                got,raw=run("state_integrated_portfolio4",portfolio_case(actual,book,book["sequence"],epoch))
                assert got==expected and decode(PORTFOLIO_STATE,raw)==got
                book=got;book_ref=expected;digest.update(raw)
            histories.append({"history":j,"epochs":5,"individual_contract_comparisons":comparisons,
                              "portfolio_sequence":book["sequence"],"final_portfolio_sha256":hashlib.sha256(encode(PORTFOLIO_STATE,book)).hexdigest(),
                              "chained_output_sha256":digest.hexdigest()})
    finally:
        proc.stdin.close();assert proc.wait(timeout=30)==0
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"runtime":"LiteSVM 0.18.1",
                      "scope":"synthetic atomic arithmetic refresh; no authorization or production state equivalence",
                      "seed":seed,"passed_histories":len(histories),"calls_by_kernel":counts,
                      "expected_rejections":rejects,"accepted_cu_by_kernel":cus,"runtime_calls":sum(counts.values()),
                      "integrated_leg_comparisons_to_individual_runtime_contracts":sum(h["individual_contract_comparisons"] for h in histories),
                      "histories":histories},indent=2))

if __name__=="__main__":main()

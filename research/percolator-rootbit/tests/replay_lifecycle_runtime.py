"""Actual multi-record lifecycle/refresh/aggregation replay on synthetic fixtures."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler
from replay_engine import snapshot,portfolio,leg_case,portfolio_case,value,encode,LEG_STATE,PORTFOLIO_STATE,MAX_A
from replay_lifecycle import inactive,control,state_input,case,CONTROL
from export_litesvm import case_wire


def main():
    p=argparse.ArgumentParser();p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--svm-dir",type=Path,required=True);p.add_argument("--elfs",type=Path,required=True);a=p.parse_args()
    comp=a.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    names=("state_synthetic_position_lifecycle","state_integrated_leg_refresh","state_integrated_portfolio4")
    programs={}
    for n in names:
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(n+".root")))));elf,_=c.build()
        assert elf==(a.elfs/(n+".so")).read_bytes();programs[n]=c.p
    proc=subprocess.Popen(["node",str(ROOT/"tests/litesvm_bridge.cjs"),str(a.svm_dir),str(a.elfs)],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    counts={n:0 for n in names};cu={n:0 for n in names};rejects={n:0 for n in names}
    def run(n,x):
        program=programs[n];row=case_wire(program,x,SIZES)|{"kernel":n}
        proc.stdin.write(json.dumps(row,separators=(",",":"))+"\n");proc.stdin.flush()
        line=proc.stdout.readline();assert line;got=json.loads(line);counts[n]+=1
        if x["status"]:
            assert not got["ok"] and got["error"]==f"InstructionError(0, Custom({x['status']}))",got
            rejects[n]+=1;return None,None
        assert got["ok"] and got["writes"]==row["writes"] and type(got["cu"]) is int and got["cu"]>0
        cu[n]+=got["cu"];records={};raws=[]
        writable=[k for k,v in program.accounts.items() if "mut" in v.flags]
        assert len(writable)==len(got["writes"])
        for k,h in zip(writable,got["writes"]):
            raw=bytes.fromhex(h);assert len(raw)==program.accounts[k].size
            records[k]={f:int.from_bytes(raw[o-88:o-88+SIZES[t]],"little") for f,(o,t) in program.accounts[k].fields.items()}
            raws.append(raw)
        return records,raws
    histories=[]
    try:
        for j in range(6):
            instance=100+j;legs=[inactive(instance,i,i%2) for i in range(4)]
            controls=[control(l) for l in legs];book=portfolio(instance);digest=hashlib.sha256()
            def life(i,m,op,new):
                before=legs[i];x=state_input(before,controls[i],op,new);fixture=case(m,before,controls[i],x);assert fixture["status"]==0
                out,raws=run(names[0],fixture);legs[i]=out["book"];controls[i]=out["control"]
                assert all(value(before,k)==value(legs[i],k) for k in ("f_cumulative","k_cumulative","b_cumulative"))
                for raw in raws:digest.update(raw)
                return x
            def refresh(i,m):
                fixture=leg_case(m,legs[i],legs[i]["sequence"]);assert fixture["status"]==0
                out,raws=run(names[1],fixture);legs[i]=out["book"]
                for raw in raws:digest.update(raw)
            def aggregate(epoch):
                nonlocal book
                fixture=portfolio_case(legs,book,book["sequence"],epoch);assert fixture["status"]==0
                out,raws=run(names[2],fixture);book=out["book"]
                for raw in raws:digest.update(raw)
            def market(i,epoch):
                # Exact divisible fixture steps so F residual and B remainder
                # can reach zero; no claim settlement inferred.
                return snapshot(instance,i,i%2,epoch,10**8*(j+1),MAX_A,50,100,
                                epoch*10**9*(1 if i%2==0 else -1),epoch*10**9,epoch*10**9)
            for i in range(4):
                m=market(i,1);x=life(i,m,0 if i<2 else 3,10**12 if i<2 else 0)
                if i==0:
                    stale=case(m,legs[i],controls[i],x);assert stale["status"]==152
                    run(names[0],stale) # API returns error only.
            aggregate(1)
            for i in range(4):
                m=market(i,2)
                if legs[i]["basis"]:refresh(i,m)
                else:life(i,m,3,0)
            life(0,market(0,2),1,2*10**12)
            life(1,market(1,2),2,0)
            assert legs[1]["basis"]==0 and value(legs[1],"quantity")==0
            aggregate(2)
            for i in range(4):
                m=market(i,3)
                if legs[i]["basis"]:refresh(i,m)
                elif i in (1,2):life(i,m,0,10**12)
                else:life(i,m,3,0)
            aggregate(3)
            histories.append({"history":j,"epoch":book["sequence"],"active_legs":sum(l["basis"]>0 for l in legs),
                              "control_revisions":[c["revision"] for c in controls],
                              "final_portfolio_sha256":hashlib.sha256(encode(PORTFOLIO_STATE,book)).hexdigest(),
                              "dataflow_sha256":digest.hexdigest()})
    finally:
        proc.stdin.close();assert proc.wait(timeout=30)==0
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"runtime":"LiteSVM 0.18.1",
                      "scope":"synthetic position observation lifecycle; no production opening/resizing/clearing or funds",
                      "passed_histories":len(histories),"runtime_calls":sum(counts.values()),"calls_by_kernel":counts,
                      "expected_rejections":rejects,"accepted_cu_by_kernel":cu,"histories":histories},indent=2))

if __name__=="__main__":main()

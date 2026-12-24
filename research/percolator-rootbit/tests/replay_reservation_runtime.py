"""Chained actual LiteSVM reserve histories and independent stock/credit checks."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler
from replay_reservation import LAYOUT,case,ref,input_for,histories,decode,encode
from replay_credit import credit_case,stock_case,R,CLASSES
from export_litesvm import case_wire


def main():
    p=argparse.ArgumentParser();p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--svm-dir",type=Path,required=True);p.add_argument("--elfs",type=Path,required=True);a=p.parse_args()
    comp=a.compiler.resolve();pin=check_compiler(comp);sys.path.insert(0,str(comp))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    names=("state_reservation_book4","source_credit_rate_math","quote_stock_reconcile_math")
    programs={}
    for name in names:
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
        assert elf==(a.elfs/(name+".so")).read_bytes()
        programs[name]=c.p
    proc=subprocess.Popen(["node",str(ROOT/"tests/litesvm_bridge.cjs"),str(a.svm_dir),str(a.elfs)],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    counts={n:0 for n in names};rejections={n:0 for n in names};cu={n:0 for n in names}
    def run(name,x,account):
        program=programs[name];row=case_wire(program,x,SIZES)|{"kernel":name}
        proc.stdin.write(json.dumps(row,separators=(",",":"))+"\n");proc.stdin.flush()
        line=proc.stdout.readline();assert line;got=json.loads(line);counts[name]+=1
        if x["status"]:
            assert not got["ok"] and got["error"]==f"InstructionError(0, Custom({x['status']}))",got
            rejections[name]+=1;return None,None
        assert got["ok"] and got["writes"]==row["writes"] and len(got["writes"])==1
        assert type(got["cu"]) is int and got["cu"]>0
        cu[name]+=got["cu"];raw=bytes.fromhex(got["writes"][0])
        result={k:int.from_bytes(raw[o-88:o-88+SIZES[t]],"little") for k,(o,t) in program.accounts[account].fields.items()}
        return result,raw
    def get128(o,f):return o[f+"0"]+(o[f+"1"]<<64)
    results=[]
    try:
        for j,(initial,steps) in enumerate(histories()):
            actual=dict(initial);expected=dict(initial);digest=hashlib.sha256();name=names[0]
            for ix,(d,op,amount) in enumerate(steps):
                x=input_for(actual,d,op,amount);status,next_expected=ref(expected,x);assert status==0
                got,raw=run(name,case(actual,x),"book")
                assert got==next_expected and decode(LAYOUT,raw)==got
                assert got["insurance_stock"]==initial["insurance_stock"]
                actual=got;expected=next_expected;digest.update(raw)
                if ix==0:
                    # Sequence mismatch rejected; the runtime returns only
                    # the error; continue from the already accepted bytes.
                    stale=case(actual,x);assert stale["status"]==152
                    run(name,stale,"book")
                if ix%6==5:
                    # Snapshot encumbrance outputs feed the independently
                    # compiled source-credit formula: no production claims.
                    pre=f"d{d}_";reserved,valid,impaired=(actual[pre+k] for k in ("reserved","valid","impaired"))
                    bound=1000*R
                    credit,raw=run(names[1],credit_case(bound,0,0,0,reserved*R,valid*R,impaired*R,0),"result")
                    assert get128(credit,"available")==((reserved-valid-impaired)*R)
                    digest.update(raw)
            # Reservation state does not change quote-stock; pass its
            # immutable stock exactly once into independently compiled math.
            classes=[0]*12;classes[CLASSES.index("insurance")]=actual["insurance_stock"]
            classes[CLASSES.index("capital")]=20
            stock,raw=run(names[2],stock_case(sum(classes)+7,classes),"result")
            assert get128(stock,"junior")==7;digest.update(raw)
            results.append({"history":j,"revision":actual["sequence"],"stock":actual["insurance_stock"],
                            "reserved_total":sum(actual[f"d{i}_reserved"] for i in range(4)),
                            "state_sha256":hashlib.sha256(encode(LAYOUT,actual)).hexdigest(),
                            "dataflow_sha256":digest.hexdigest()})
    finally:
        proc.stdin.close();assert proc.wait(timeout=30)==0
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"runtime":"LiteSVM 0.18.1",
        "scope":"synthetic encumbrance relabeling; no authenticated claims or token movements","seed":20270109,
        "passed_histories":len(results),"runtime_calls":sum(counts.values()),"calls_by_kernel":counts,
        "expected_rejections":rejections,"accepted_cu_by_kernel":cu,"histories":results},indent=2))

if __name__=="__main__":main()

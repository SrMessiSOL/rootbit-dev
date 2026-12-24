"""Actual LiteSVM dataflow across independent arithmetic projections.

Synthetic source domains are unique per leg; the host supplies every
aggregate and freshness-factor fixture. No provenance or approval is inferred.
"""
import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path
from replay_wide import ROOT,check_compiler
from replay_credit import R,S,credit_case,soft_case,stock_case,CLASSES
from replay_risk import portfolio_case
from export_litesvm import case_wire


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--svm-dir",type=Path,required=True)
    p.add_argument("--elfs",type=Path,required=True)
    args=p.parse_args()
    compiler=args.compiler.resolve();pin=check_compiler(compiler);sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program,SIZES
    names=("source_credit_rate_math","soft_credit_math","quote_stock_reconcile_math","portfolio_valuation4")
    programs={}
    for name in names:
        c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))));elf,_=c.build()
        assert elf==(args.elfs/(name+".so")).read_bytes()
        programs[name]=c.p
    proc=subprocess.Popen(["node",str(ROOT/"tests/litesvm_bridge.cjs"),str(args.svm_dir),str(args.elfs)],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    calls={n:0 for n in names}
    total_cu={n:0 for n in names}
    def run(name,case):
        assert case["status"]==0
        program=programs[name];row=case_wire(program,case,SIZES)|{"kernel":name}
        proc.stdin.write(json.dumps(row,separators=(",",":"))+"\n");proc.stdin.flush()
        line=proc.stdout.readline();assert line
        got=json.loads(line);assert got["ok"] and got["writes"]==row["writes"]
        assert len(got["writes"])==1 and type(got["cu"]) is int and got["cu"]>0
        calls[name]+=1;total_cu[name]+=got["cu"]
        raw=bytes.fromhex(got["writes"][0])
        assert len(raw)==program.accounts["result"].size
        values={k:int.from_bytes(raw[offset-88:offset-88+SIZES[typ]],"little")
                for k,(offset,typ) in program.accounts["result"].fields.items()}
        return values,raw
    def get128(values,k):
        return values[k+"0"]+(values[k+"1"]<<64)
    seed=20270105;rng=random.Random(seed);histories=[]
    try:
        for j in range(12):
            digest=hashlib.sha256()
            fresh_total=0;insurance_total=0;soft_total=0;legs=[]
            capital=rng.randrange(10**7,10**12);fee=rng.randrange(10**5);penalty=rng.randrange(10**5)
            lag=rng.randrange(10**5)
            for i in range(4):
                # Four distinct synthetic sources, one positive face each.
                face=rng.randrange(1,10**9)
                claim_atoms=face+rng.randrange(10**9)
                fresh=rng.randrange(claim_atoms+1)
                insurance=rng.randrange(claim_atoms+1-fresh)
                if j==0:fresh=insurance=0
                if j==1:fresh=claim_atoms;insurance=0
                # No reservation lifecycle or active liens in these fixtures.
                rate,raw=run("source_credit_rate_math",credit_case(claim_atoms*R,face*R,fresh*R,0,
                                                                   insurance*R,0,0,0))
                digest.update(raw)
                actual_rate=rate["rate"]
                assert get128(rate,"available")==((fresh+insurance)*R)
                factors=[rng.randrange(S+1) for _ in range(8)]
                if j in (0,1):factors=[S]*8
                soft,raw=run("soft_credit_math",soft_case(face,factors,actual_rate))
                digest.update(raw)
                credit=get128(soft,"soft_value")
                assert credit<=fresh+insurance and credit<=face
                soft_total+=credit;fresh_total+=fresh;insurance_total+=insurance
                mm=rng.randrange(0,100);im=mm+rng.randrange(1,100)
                legs.append((rng.randrange(10**8),rng.randrange(1,10**9),mm,im,rng.randrange(10**5)))
            # Independent static vault-stock calculation; reservation views
            # are intentionally not included a second time as stock classes.
            classes=[0]*12
            classes[CLASSES.index("capital")]=capital
            classes[CLASSES.index("insurance")]=insurance_total
            classes[CLASSES.index("backing_principal")]=fresh_total
            classes[CLASSES.index("rounding_residue")]=rng.randrange(1000)
            classes[CLASSES.index("surplus")]=rng.randrange(10000)
            junior=rng.randrange(10**7)
            stock,raw=run("quote_stock_reconcile_math",stock_case(sum(classes)+junior,classes))
            digest.update(raw);assert get128(stock,"junior")==junior
            valuation,raw=run("portfolio_valuation4",portfolio_case(capital,fee,penalty,lag,legs))
            digest.update(raw)
            deductions=get128(valuation,"deductions")
            # Informational equity operands only. No source credit lien,
            # withdrawal, trade, health certificate, or eligibility decision.
            histories.append({"scenario":j,"soft_sum":soft_total,"capital":capital,"deductions":deductions,
                              "no_positive_credit_equity":capital-deductions,
                              "soft_inclusive_equity":capital+soft_total-deductions,
                              "gross_maintenance":get128(valuation,"gross_maint"),
                              "gross_initial":get128(valuation,"gross_initial"),
                              "junior_residual":junior,"output_sha256":digest.hexdigest()})
    finally:
        proc.stdin.close();assert proc.wait(timeout=30)==0
    print(json.dumps({"compiler":__version__,"compiler_commit":pin["commit"],"runtime":"LiteSVM 0.18.1",
                      "seed":seed,"passed":len(histories),"runtime_calls":sum(calls.values()),
                      "calls_by_kernel":calls,"cu_by_kernel":total_cu,"histories":histories,
                      "scope":"synthetic host dataflow, supplied aggregates; no approval or custody"},indent=2))

if __name__=="__main__":main()

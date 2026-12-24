"""Compose all four state ELFs into an offline, four-asset synthetic sequence.

The host wires index/valuation records between calls; this is NOT one SVM
instruction, a protocol state machine, or an authorization implementation.
No token flows or external data. All state checks use an independent oracle.
"""
import argparse
import hashlib
import json
import random
import sys
import subprocess
from pathlib import Path
from replay_wide import ROOT,check_compiler
from replay_state import asset,loss,fund_input,fund_ref,loss_ref,portfolio_ref
from replay_funding_leg import leg,reference as leg_ref
from state_layouts import (ASSET_FUNDING,FUNDING_LEG,LOSS_CARRY,MARKET,PORTFOLIO,
                           words,value,encode,decode,WORD_MAX)

LAYOUTS={
    "state_funding_accrual":{"book":ASSET_FUNDING},
    "state_funding_leg_carry":{"book":FUNDING_LEG},
    "state_loss_carry":{"book":LOSS_CARRY},
    "state_portfolio_revalue4":{"market":MARKET,"book":PORTFOLIO},
}
MAX_A=10**15
DEN=10**21


class Machine:
    def __init__(self,compiler):
        self.programs={};self.steps={};self.calls={}
        sys.path.insert(0,str(compiler))
        from rb import ir, project
        from rb.compiler import Compiler
        from rb.language import Program
        from rb.dev import simulate
        self.simulate=simulate
        for name,layouts in LAYOUTS.items():
            c=Compiler(Program(ir.encode(project.source(ROOT/"src"/(name+".root")))))
            elf,_=c.build()
            for k,layout in layouts.items():
                assert c.p.accounts[k].size==len(layout)*8
                assert {f:o-88 for f,(o,_) in c.p.accounts[k].fields.items()}=={f:8*i for i,f in enumerate(layout)}
            self.programs[name]=(c,elf)
            self.steps[name]=0;self.calls[name]=0

    def accept(self,name,accounts,inputs,expected):
        c,elf=self.programs[name]
        for a,layout in LAYOUTS[name].items():
            accounts[a]=decode(layout,encode(layout,accounts[a]))
        case={"accounts":accounts,"inputs":inputs,"status":0,
              "expect":{f"{a}.{k}":v for a,r in expected.items() for k,v in r.items()}}
        r=self.simulate(c,elf,case)
        self.calls[name]+=1;self.steps[name]+=r["local_cu"]
        return {a:decode(layout,encode(layout,{k:r["state"][a+"."+k] for k in layout}))
                for a,layout in LAYOUTS[name].items()}


class RuntimeMachine(Machine):
    """Same host choreography, but state bytes returned by actual LiteSVM."""
    def __init__(self,compiler,svm_dir,elfs):
        super().__init__(compiler)
        from rb.language import SIZES
        self.sizes=SIZES
        from export_litesvm import case_wire
        self.wire=case_wire
        manifest=json.loads((elfs/"manifest.json").read_text())
        for name,(_,binary) in self.programs.items():
            assert hashlib.sha256(binary).hexdigest()==manifest["kernels"][name]["sha256"]
            assert binary==(elfs/(name+".so")).read_bytes()
        self.proc=subprocess.Popen(["node",str(ROOT/"tests"/"litesvm_bridge.cjs"),str(svm_dir),str(elfs)],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)

    def accept(self,name,accounts,inputs,expected):
        c,_=self.programs[name]
        case={"accounts":accounts,"inputs":inputs,"status":0,
              "expect":{f"{a}.{k}":v for a,r in expected.items() for k,v in r.items()}}
        row=self.wire(c.p,case,self.sizes)|{"kernel":name}
        self.proc.stdin.write(json.dumps(row,separators=(",",":"))+"\n")
        self.proc.stdin.flush()
        line=self.proc.stdout.readline()
        assert line,"LiteSVM bridge terminated"
        result=json.loads(line)
        assert result["ok"],result
        assert result["writes"]==row["writes"],(name,result["writes"],row["writes"])
        assert type(result["cu"]) is int and result["cu"]>0
        self.calls[name]+=1;self.steps[name]+=result["cu"]
        # Decode actual bytes in VM write order; immutable account inputs
        # are kept as supplied, not claimed as inspected post-state.
        writes=iter(result["writes"])
        out={}
        for a,layout in LAYOUTS[name].items():
            out[a]=decode(layout,bytes.fromhex(next(writes))) if "mut" in c.p.accounts[a].flags else accounts[a].copy()
        assert next(writes,None) is None
        return out

    def close(self):
        self.proc.stdin.close()
        if self.proc.wait(timeout=30)!=0:raise RuntimeError("LiteSVM bridge failed")

def init_portfolio(side):
    p={"version":1,"capital":10**16,"fee_debt":0,"equity_penalty":0}
    for i in range(4):
        p.update({f"l{i}_{k}":v for k,v in (("basis",(i+1)*10**11),("short",side),("a_basis",MAX_A),("loss",0))})
    return p|{k:0 for k in PORTFOLIO if k not in p}


def init_state():
    return {
        "assets":[asset(price=(i+1)*10**8) for i in range(4)],
        "funding":[[leg(basis=(i+1)*10**11,a=MAX_A) for i in range(4)] for _ in range(2)],
        "loss":[[loss(weight=(i+1)*10**11) for i in range(4)] for _ in range(2)],
        "portfolios":[init_portfolio(side) for side in (0,1)]
    }


def market_snapshot(state,seq):
    m={"version":1,"sequence":seq,"lag_penalty":0}
    for i,a in enumerate(state["assets"]):
        m.update({f"m{i}_{k}":v for k,v in (("price",a["price"]),("a_long",a["a_long"]),("a_short",a["a_short"]),
                                          ("maint_bps",50),("initial_bps",100))})
    return m


def fill_loss_operands(state,side):
    b=state["portfolios"][side].copy()
    for i in range(4):
        funding=value(state["funding"][side][i],"cumulative",True)
        synthetic_loss=value(state["loss"][side][i],"cumulative")
        # Host-only projection of negative funding and synthetic loss into
        # valuation's supplied loss field; no credit or token accounting.
        amount=max(0,-funding)+synthetic_loss
        assert 0<=amount<=WORD_MAX
        b[f"l{i}_loss"]=amount
    return b


def verify_carry(state,idx):
    # In this fixture each paired side uses the same A and basis. Their
    # chosen basis divides D exactly for assets 0,1,3, not asset 2.
    for side in range(2):
        f=state["funding"][side][idx]
        a=state["assets"][idx]
        target=value(a,"f_long" if side==0 else "f_short",True)
        snap=value(f,"f_snap",True)
        assert 0<=(target-snap)*f["basis"]<f["a_basis"]*10**6
        l=state["loss"][side][idx]
        q,r=divmod(value(l,"weight")*value(l,"b_snap"),DEN)
        assert (q,r)==(value(l,"cumulative"),value(l,"b_rem"))
    assert value(state["assets"][idx],"f_long",True)+value(state["assets"][idx],"f_short",True)<=0


def digest(state):
    h=hashlib.sha256()
    for a in state["assets"]:h.update(encode(ASSET_FUNDING,a))
    for key,layout in (("funding",FUNDING_LEG),("loss",LOSS_CARRY)):
        for row in state[key]:
            for x in row:h.update(encode(layout,x))
    for b in state["portfolios"]:h.update(encode(PORTFOLIO,b))
    return h.hexdigest()


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--scenarios",type=int,default=3);cli.add_argument("--ticks",type=int,default=4)
    cli.add_argument("--seed",type=int,default=20261231)
    cli.add_argument("--svm-dir",type=Path)
    cli.add_argument("--elfs",type=Path)
    args=cli.parse_args()
    if not 1<=args.scenarios<=100 or not 1<=args.ticks<=100:cli.error("sample range")
    compiler=args.compiler.resolve();pin=check_compiler(compiler)
    if bool(args.svm_dir)!=bool(args.elfs):cli.error("both --svm-dir and --elfs required")
    machine=RuntimeMachine(compiler,args.svm_dir,args.elfs) if args.svm_dir else Machine(compiler)
    rng=random.Random(args.seed)
    from rb import __version__
    scenarios=[]
    for j in range(args.scenarios):
        state=init_state();ref=init_state()
        for tick in range(1,args.ticks+1):
            # Supplied, synthetic segment price and signed funding rate.
            for i in range(4):
                inp=fund_input(state["assets"][i]["last_slot"]+rng.randrange(1,1000),rng.randrange(1,10**10),
                               rng.randrange(10001),rng.randrange(2))
                status,out=fund_ref(ref["assets"][i],inp);assert status==0
                state["assets"][i]=machine.accept("state_funding_accrual",{"book":state["assets"][i]},inp,{"book":out})["book"]
                ref["assets"][i]=out
                for side in (0,1):
                    field="f_long" if side==0 else "f_short"
                    actual_target=value(state["assets"][i],field,True)
                    target=value(ref["assets"][i],field,True)
                    status,out=leg_ref(ref["funding"][side][i],target);assert status==0
                    state["funding"][side][i]=machine.accept("state_funding_leg_carry",{"book":state["funding"][side][i]},
                        words("target",actual_target,True),{"book":out})["book"]
                    ref["funding"][side][i]=out
                    delta=rng.randrange(0,10**20)
                    actual_target=value(state["loss"][side][i],"b_snap")+delta
                    target=value(ref["loss"][side][i],"b_snap")+delta
                    status,out=loss_ref(ref["loss"][side][i],words("target",target));assert status==0
                    state["loss"][side][i]=machine.accept("state_loss_carry",{"book":state["loss"][side][i]},
                        words("target",actual_target),{"book":out})["book"]
                    ref["loss"][side][i]=out
                verify_carry(state,i)
            m=market_snapshot(state,tick);mr=market_snapshot(ref,tick)
            assert m==mr
            for side in (0,1):
                b=fill_loss_operands(state,side);br=fill_loss_operands(ref,side)
                status,out=portfolio_ref(mr,br);assert status==0
                state["portfolios"][side]=machine.accept("state_portfolio_revalue4",{"market":m,"book":b},{},{"market":mr,"book":out})["book"]
                ref["portfolios"][side]=out
            assert state==ref
        scenarios.append({"scenario":j,"state_sha256":digest(state),"reference_sha256":digest(ref)})
        print(f"scenario {j+1}/{args.scenarios} passed",file=sys.stderr,flush=True)
    report={"compiler":__version__,"compiler_commit":pin["commit"],"seed":args.seed,
        "scope":"host-composed synthetic index and valuation state; not one ELF or actual SVM CU",
        "assets":4,"portfolios":2,"ticks_per_scenario":args.ticks,"passed":len(scenarios),
        "kernel_calls":machine.calls,"total_calls":sum(machine.calls.values()),"local_steps":machine.steps,
        "scenarios":scenarios}
    if args.svm_dir:
        machine.close()
        report["runtime"]="LiteSVM 0.18.1 (pinned Rootbit Playground WASM)"
        report["scope"]="host composition; fresh local unsigned LiteSVM call; actual returned writable bytes feed the next call"
        report["runtime_cu"]=report.pop("local_steps")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()

"""Rootbit Port CLI: source inventory, conservative lowering and local verification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import __version__
from .parser import inventory,parse,Unsupported
from .typed_ir import type_function
from .lower import lower,nwords
from .reference import run,cases,percolator_math,PERCO_NAMES

DATA=Path(__file__).resolve().parent
MAX_FILE=2_000_000
MAX_TOTAL=12_000_000
UPSTREAM_BLOB="e57bba6bbb9695ff90cd113ab1838f2a89238bed"
UPSTREAM_COMMIT="afdadecaf807ff6f39a7f752e35d0cc5b2042ae1"
MASK=(1<<64)-1

def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def dump(o):return json.dumps(o,indent=2,ensure_ascii=False)+"\n"
def write_json(path,o):path.write_text(dump(o),encoding="utf-8")

def source_files(source):
    root=source.resolve()
    if root.is_file():
        if root.suffix!=".rs":raise ValueError("expected a Rust .rs file")
        files=[(root.name,root)]
    elif root.is_dir():
        files=[]
        for here,dirs,fs in os.walk(root,followlinks=False):
            dirs[:]=sorted(d for d in dirs if not d.startswith(".") and d not in ("target","node_modules") and not (Path(here)/d).is_symlink())
            for f in sorted(fs):
                p=Path(here)/f
                if p.suffix==".rs" and not p.is_symlink():files.append((p.relative_to(root).as_posix(),p))
    else:raise ValueError("source missing")
    if not files:raise ValueError("no Rust source files found")
    total=0
    for rel,p in files:
        size=p.stat().st_size;total+=size
        if size>MAX_FILE or total>MAX_TOTAL:raise ValueError("source inventory size limit exceeded")
        b=p.read_bytes();yield rel,p,b,b.decode("utf-8")

def inspect(source,selected=None):
    report={"schema":1,"port_version":__version__,"scope":"top-level free functions only; no Cargo, macro expansion or module/type resolution",
            "files":[],"functions":[],"nested_fn_tokens_not_analyzed":0,"unclassified_top_level_tokens":0}
    translated={};requested=set(selected or ());found=set()
    for rel,p,b,s in source_files(source):
        fileinfo={"path":rel,"sha256":sha(b),"git_blob_sha1":blob(b),"bytes":len(b)}
        try:fs,nested,unclassified=inventory(s)
        except Unsupported as e:
            fileinfo["diagnostic"]=str(e);fileinfo["status"]="blocked";report["files"].append(fileinfo);continue
        fileinfo["top_level_functions"]=len(fs);fileinfo["nested_fn_tokens_not_analyzed"]=nested
        fileinfo["unclassified_top_level_tokens"]=unclassified
        report["nested_fn_tokens_not_analyzed"]+=nested;report["unclassified_top_level_tokens"]+=unclassified;report["files"].append(fileinfo)
        for f in fs:
            key=rel+"::"+f.name
            if selected and f.name not in requested and key not in requested:continue
            found.update(x for x in requested if x in (f.name,key))
            item={"path":rel,"function":f.name,"line":f.line,"source_slice_sha256":sha(s[f.start:f.end].encode())}
            artifact=f.name.lower()+"_"+sha(key.encode())[:8]
            try:
                parsed=parse(f);params,ret,ir=type_function(parsed)
                text=lower(parsed.name,params,ret,ir)
                item|={"status":"translated","artifact":artifact,"params":[list(x) for x in params],
                        "return_type":ret,"rootbit_sha256":sha(text.encode())}
                if artifact in translated:raise Unsupported("ambiguous duplicate function")
                translated[artifact]=(item,params,ret,ir,text,p)
            except Unsupported as e:item|={"status":"blocked","diagnostic":str(e)}
            report["functions"].append(item)
    if requested-found:raise ValueError("requested function(s) not found: "+", ".join(sorted(requested-found)))
    report["translated"]=sum(x["status"]=="translated" for x in report["functions"])
    report["blocked"]=sum(x["status"]=="blocked" for x in report["functions"])
    report["complete"]=report["translated"]>0 and report["blocked"]==0 and report["nested_fn_tokens_not_analyzed"]==0 and report["unclassified_top_level_tokens"]==0 and not selected and all("diagnostic" not in f for f in report["files"]) and source.is_file()
    report["selected"]=list(selected or [])
    return report,translated

def emit(report,translated,out):
    out.mkdir(parents=True,exist_ok=False)
    for n,(_,_,_,_,src,_) in translated.items():
        (out/(n+".root")).write_text(src,encoding="utf-8")
    write_json(out/"port-manifest.json",report)

def verify_compiler(path):
    root=path.resolve();pin=json.loads((DATA/"compiler-blobs.json").read_text())
    for f,h in pin["git_blob_sha1"].items():
        if blob((root/f).read_bytes())!=h:raise ValueError("compiler blob mismatch: "+f)
    sys.path.insert(0,str(root))
    return pin

def load_compiler(root):
    pin=verify_compiler(root)
    from rb import ir,project,__version__ as ver
    from rb.compiler import Compiler
    from rb.language import Program
    def compile(path):
        c=Compiler(Program(ir.encode(project.source(path))));elf,_=c.build()
        if not elf.startswith(b"\x7fELF"):raise ValueError("compiler did not produce ELF")
        return c,elf
    return pin,ver,compile

def port_manifest(path):
    p=path/"port-manifest.json";m=json.loads(p.read_text())
    if m["schema"]!=1 or m["port_version"]!=__version__:raise ValueError("unsupported port manifest version")
    return m

def artifact_path(port,item):
    n=item["artifact"]
    if not re.fullmatch(r"[a-z_][a-z_0-9]*",n):raise ValueError("invalid artifact name")
    p=port/(n+".root")
    if p.is_symlink() or sha(p.read_bytes())!=item["rootbit_sha256"]:raise ValueError("generated source hash mismatch: "+n)
    return p

def build(port,compiler,out):
    m=port_manifest(port);pin,ver,compile=load_compiler(compiler)
    compiled={}
    for item in m["functions"]:
        if item["status"]!="translated":continue
        path=artifact_path(port,item);c,elf=compile(path);compiled[item["artifact"]]=(elf,item)
    if not compiled:raise ValueError("no translated functions")
    out.mkdir(parents=True,exist_ok=False)
    manifest={"schema":1,"compiler":ver,"compiler_commit":pin["commit"],"port_manifest_sha256":sha((port/"port-manifest.json").read_bytes()),"kernels":{}}
    for name,(elf,item) in compiled.items():
        (out/(name+".so")).write_bytes(elf)
        manifest["kernels"][name]={"bytes":len(elf),"sha256":sha(elf),"rootbit_sha256":item["rootbit_sha256"]}
    write_json(out/"manifest.json",manifest);return manifest

def encode_value(t,v):
    return [(v>>(64*i))&MASK for i in range(nwords(t))]

def fixture(params,ret,values,status,expected):
    inp={f"arg{i}_{j}":w for i,((_,t),v) in enumerate(zip(params,values)) for j,w in enumerate(encode_value(t,v))}
    old={f"value{j}":0xA5A5A5A5A5A5A5A5 for j in range(nwords(ret))}
    post=old if status else {f"value{j}":w for j,w in enumerate(encode_value(ret,expected))}
    return {"inputs":inp,"accounts":{"result":old},"status":status,"expect":{"result."+k:v for k,v in post.items()}}

def wire(program,case,sizes):
    def enc(layout,record,size,base):
        if set(layout)!=set(record):raise ValueError("fixture ABI mismatch")
        b=bytearray(size)
        for k,(off,t) in layout.items():
            b[off-base:off-base+sizes[t]]=record[k].to_bytes(sizes[t],"little")
        return bytes(b)
    data=enc(program.inputs,case["inputs"],program.input_size,0)
    a=program.accounts["result"];raw=enc(a.fields,case["accounts"]["result"],a.size,88)
    post=enc(a.fields,{k:case["expect"]["result."+k] for k in a.fields},a.size,88)
    return {"data":data.hex(),"accounts":(bytes([3])+len(raw).to_bytes(2,"little")+raw).hex(),"writes":[post.hex()],"status":case["status"]}

def rust_reference(joblist,translated,rustc):
    # Only exact pinned upstream code is permitted. No Cargo build scripts.
    pins=json.loads((DATA/"percolator-source-pins.json").read_text())["files"]
    names=sorted({item[0] for item in joblist})
    if not shutil.which(rustc):
        return {"status":"not_run","reason":"rustc unavailable","cases":0,"planned_functions":names}
    arms=[];prefix=[];wide_added=False
    for name in names:
        item,params,ret,_,_,path=translated[name]
        if name not in PERCO_NAMES or path.name not in pins or blob(path.read_bytes())!=pins[path.name]:
            raise ValueError("Rust reference requires exact pinned Percolator source and supported function")
        if path.name=="wide_math.rs":
            if not wide_added:
                prefix.append("#[path = "+json.dumps(str(path.resolve()),ensure_ascii=False)+"] mod wide_math;")
                wide_added=True
            target="wide_math::"+name
        elif path.name=="v16.rs" and name=="trade_account_requires_initial_margin":
            source=path.read_text()
            f=next(f for f in inventory(source)[0] if f.name==name)
            fragment=source[f.start:f.end]
            if sha(fragment.encode())!=item["source_slice_sha256"]:raise ValueError("reference slice mismatch")
            prefix.append(fragment);target=name
        else:raise ValueError("unsupported reference module")
        expr=", ".join(f'p[{i+1}].parse::<{t}>().unwrap()' for i,(_,t) in enumerate(params))
        arms.append(f'"{name}" => std::panic::catch_unwind(|| {target}({expr})).map(|x| x.to_string()),')
    harness="\n".join(prefix)+'\nuse std::io::{self, BufRead};\nfn main(){std::panic::set_hook(Box::new(|_| {}));for l in io::stdin().lock().lines(){let l=l.unwrap();let p:Vec<&str>=l.split_whitespace().collect();let r=match p[0]{\n'+"\n".join(arms)+'\n_=>panic!("unknown operation"),};match r {Ok(x)=>println!("ok {}",x),Err(_)=>println!("panic")}}}'
    with tempfile.TemporaryDirectory() as temp:
        src=Path(temp)/"oracle.rs";exe=Path(temp)/"oracle";src.write_text(harness)
        subprocess.run([rustc,"--edition=2021","-O","-C","overflow-checks=yes",str(src),"-o",str(exe)],check=True,capture_output=True,timeout=180)
        rows=[]
        for name,vals,_,_ in joblist:
            _,params,_,_,_,_=translated[name]
            rows.append(name+" "+" ".join(("true" if v else "false") if t=="bool" else str(v) for (_,t),v in zip(params,vals)))
        got=subprocess.run([str(exe)],input="\n".join(rows)+"\n",text=True,check=True,capture_output=True,timeout=180).stdout.splitlines()
    if len(got)!=len(joblist):raise ValueError("Rust oracle result count mismatch")
    for (name,vals,status,v),actual in zip(joblist,got):
        _,_,ret,_,_,_=translated[name]
        expected="panic" if status else "ok "+(("true" if v else "false") if ret=="bool" else str(v))
        if actual!=expected:raise ValueError("Rust differential mismatch: "+name)
    return {"status":"passed","cases":len(joblist),"commit":UPSTREAM_COMMIT,
            "scope":"original wide_math.rs module and exact extracted pure v16 predicate; not whole crate"}

def verify(source,port,elfdir,compiler,svm,out,samples,seed,local,perco,require_rust):
    m=port_manifest(port);fresh,translated=inspect(source,m["selected"])
    if fresh!=m:raise ValueError("source or translation manifest changed")
    pin,ver,compile=load_compiler(compiler)
    build_manifest=json.loads((elfdir/"manifest.json").read_text())
    if build_manifest["compiler_commit"]!=pin["commit"] or build_manifest["port_manifest_sha256"]!=sha((port/"port-manifest.json").read_bytes()):
        raise ValueError("build manifest provenance mismatch")
    if perco:
        pins=json.loads((DATA/"percolator-source-pins.json").read_text())["files"]
        if not all(Path(f["path"]).name in pins and f["git_blob_sha1"]==pins[Path(f["path"]).name] for f in m["files"]):raise ValueError("Percolator math oracle requires pinned source")
    out.mkdir(parents=True,exist_ok=False)
    from rb.language import SIZES
    from rb.dev import simulate
    jobs=[];rustjobs=[];rustmap={};counts={}
    for artifact,(item,params,ret,stmts,text,path) in translated.items():
        c,elf=compile(artifact_path(port,item))
        if elf!=(elfdir/(artifact+".so")).read_bytes() or sha(elf)!=build_manifest["kernels"][artifact]["sha256"]:
            raise ValueError("compiled ELF mismatch: "+artifact)
        name=item["function"];rustmap[name]=(item,params,ret,stmts,text,path)
        n=0;accepted=0;errors={}
        for vals in cases(params,samples,seed):
            st,v=run(params,ret,stmts,vals)
            if perco and name in PERCO_NAMES:
                expected=percolator_math(name,vals)
                if (st,v)!=expected:raise ValueError("typed IR / independent mathematical oracle mismatch: "+name)
                rustjobs.append((name,vals,st,v))
            elif perco:raise ValueError("no independent math contract for "+name)
            x=fixture(params,ret,vals,st,v)
            if local:
                sim=simulate(c,elf,x)
                if sim["status"]!=st:raise ValueError("local simulator mismatch: "+name)
            row=wire(c.p,x,SIZES)|{"kernel":artifact,"suite":"rootbit-port","index":n}
            jobs.append(row);n+=1
            if not st:accepted+=1
            else:errors[str(st)]=errors.get(str(st),0)+1
        label=name if sum(v[0]["function"]==name for v in translated.values())==1 else item["path"]+"::"+name
        counts[label]={"cases":n,"accepted":accepted,"expected_rejections":dict(sorted(errors.items())),"artifact":artifact}
        print(f"{name}: {n} differential fixtures prepared",file=sys.stderr,flush=True)
    fixturefile=out/"fixtures.jsonl"
    fixturefile.write_text("".join(json.dumps(row,separators=(",",":"))+"\n" for row in jobs))
    if not svm:raise ValueError("pinned LiteSVM directory required for verify")
    proc=subprocess.run(["node",str(DATA/"run_litesvm.cjs"),str(svm),str(elfdir),str(elfdir/"manifest.json"),str(fixturefile)],
                        check=False,text=True,capture_output=True,timeout=180)
    if proc.returncode:
        (out/"runtime-error.txt").write_text(proc.stdout+"\n"+proc.stderr)
        raise ValueError("LiteSVM differential mismatch; see runtime-error.txt")
    runtime=json.loads(proc.stdout);write_json(out/"runtime.json",runtime)
    if not jobs or runtime["passed"]!=len(jobs) or runtime["failed"]:raise ValueError("runtime receipt mismatch")
    rust=rust_reference(rustjobs,rustmap,"rustc") if perco else {"status":"not_requested","cases":0}
    receipt={"port_version":__version__,"compiler":ver,"compiler_commit":pin["commit"],"source_manifest_sha256":sha((port/"port-manifest.json").read_bytes()),
             "functions":counts,"cases":len(jobs),"lite_svm_passed":runtime["passed"],"local_simulator":local,
             "oracle":"typed IR and independent Percolator mathematical contracts" if perco else "typed IR interpreter",
             "rust_reference":rust,"complete_input_subset":m["complete"],"full_repository_translation":False,"blocked_functions":m["blocked"],
             "nested_fn_tokens_not_analyzed":m["nested_fn_tokens_not_analyzed"],"unclassified_top_level_tokens":m["unclassified_top_level_tokens"],
             "scope":"checked scalar pure functions only; accepted output bytes and expected custom errors; no runtime rejection state"}
    write_json(out/"verification.json",receipt)
    print(dump(receipt),end="")
    if require_rust and rust["status"]!="passed":return 2
    return 0

def main(argv=None):
    p=argparse.ArgumentParser(prog="rootbit-port");p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("scan",help="inventory and lower supported functions without writing files");q.add_argument("source",type=Path);q.add_argument("--function",action="append")
    q=sub.add_parser("translate",help="emit pure Rootbit programs and manifest");q.add_argument("source",type=Path);q.add_argument("--out",type=Path,required=True);q.add_argument("--function",action="append");q.add_argument("--require-complete",action="store_true")
    q=sub.add_parser("build",help="compile translated programs with pinned Rootbit");q.add_argument("port",type=Path);q.add_argument("--compiler",type=Path,required=True);q.add_argument("--out",type=Path,required=True)
    q=sub.add_parser("verify",help="compare local actual LiteSVM against reference");q.add_argument("source",type=Path);q.add_argument("--port",type=Path,required=True);q.add_argument("--elfs",type=Path,required=True);q.add_argument("--compiler",type=Path,required=True);q.add_argument("--svm-dir",type=Path,required=True);q.add_argument("--out",type=Path,required=True);q.add_argument("--samples",type=int,default=80);q.add_argument("--seed",type=int,default=20270111);q.add_argument("--local",action="store_true");q.add_argument("--percolator",action="store_true");q.add_argument("--require-rust",action="store_true")
    q=sub.add_parser("port",help="scan, translate, compile and verify in one isolated output directory")
    q.add_argument("source",type=Path);q.add_argument("--out",type=Path,required=True)
    q.add_argument("--compiler",type=Path,required=True);q.add_argument("--svm-dir",type=Path,required=True)
    q.add_argument("--samples",type=int,default=80);q.add_argument("--seed",type=int,default=20270111)
    q.add_argument("--function",action="append");q.add_argument("--require-complete",action="store_true")
    q.add_argument("--percolator",action="store_true");q.add_argument("--require-rust",action="store_true")
    q=sub.add_parser("benchmark",help="render verified local CU and ELF bytes");q.add_argument("verification",type=Path)
    a=p.parse_args(argv)
    try:
        if a.cmd in ("scan","translate"):
            report,translated=inspect(a.source,a.function)
            if a.cmd=="translate":
                if a.require_complete and not report["complete"]:print(dump(report),end="");return 2
                if not translated:print(dump(report),end="");return 2
                emit(report,translated,a.out)
            print(dump(report),end="");return 0
        if a.cmd=="build":print(dump(build(a.port,a.compiler,a.out)),end="");return 0
        if a.cmd in ("verify","port"):
            if not 0<=a.samples<=10000:p.error("samples must be 0..10000")
            if a.require_rust and not a.percolator:p.error("--require-rust requires --percolator")
            if a.cmd=="port":
                report,translated=inspect(a.source,a.function)
                if not translated or (a.require_complete and not report["complete"]):
                    print(dump(report),end="");return 2
                a.out.mkdir(parents=True,exist_ok=False)
                emit(report,translated,a.out/"port")
                build(a.out/"port",a.compiler,a.out/"elfs")
                return verify(a.source,a.out/"port",a.out/"elfs",a.compiler,a.svm_dir,a.out/"verify",a.samples,a.seed,True,a.percolator,a.require_rust)
            return verify(a.source,a.port,a.elfs,a.compiler,a.svm_dir,a.out,a.samples,a.seed,a.local,a.percolator,a.require_rust)
        if a.cmd=="benchmark":
            r=json.loads((a.verification/"verification.json").read_text());runtime=json.loads((a.verification/"runtime.json").read_text())
            if r["lite_svm_passed"]!=runtime["passed"] or runtime["failed"]:raise ValueError("invalid verification receipt")
            print(dump({"scope":"local LiteSVM only, not a Rust-vs-Rootbit benchmark","rust_reference":r["rust_reference"],
                        "functions":{n:runtime["kernels"][v["artifact"]] for n,v in r["functions"].items()}}),end="");return 0
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as e:
        print(f"rootbit-port: {e}",file=sys.stderr);return 1

if __name__=="__main__":sys.exit(main())

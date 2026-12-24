"""Optional true cross-language arithmetic replay (requires rustc).

Builds the original pinned Percolator wide_math.rs as a standalone Rust oracle
and compares its outputs with separately compiled Rootbit ELF simulations.
This is a research harness, not a validator test or a security audit.
"""
import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from replay_full import correction_vectors, full_vectors, mul_div_case
from replay_wide import ROOT, check_compiler, digits

UPSTREAM_COMMIT="afdadecaf807ff6f39a7f752e35d0cc5b2042ae1"
UPSTREAM_BLOB="e57bba6bbb9695ff90cd113ab1838f2a89238bed"


def get_upstream(source):
    p=source.resolve()
    b=p.read_bytes()
    actual=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
    if actual!=UPSTREAM_BLOB:raise RuntimeError("Percolator wide_math.rs blob mismatch")
    return p


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--percolator-wide-math",type=Path,required=True)
    cli.add_argument("--samples",type=int,default=80)
    cli.add_argument("--digit-samples",type=int,default=500)
    cli.add_argument("--seed",type=int,default=20261225)
    args=cli.parse_args()
    if not 0<=args.samples<=1000 or not 0<=args.digit_samples<=10000:cli.error("samples out of range")
    compiler=args.compiler.resolve()
    pin=check_compiler(compiler)
    upstream=get_upstream(args.percolator_wide_math)
    sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    from rb.dev import simulate
    rng=random.Random(args.seed)
    _,chosen=correction_vectors(rng,args.digit_samples)
    _,_,vectors=full_vectors(rng,args.samples,chosen)
    jobs=[]
    for ceil in (False,True):
        for a,b,d in vectors:
            c=mul_div_case(a,b,d,ceil)
            if not ceil and c["status"]:continue
            # Send only valid floor calls; checked ceiling handles None.
            words=[str(v) for prefix,n in (("a",a),("b",b),("d",d))
                   for v in digits(prefix,n,4).values()]
            jobs.append((ceil,c,("ceil" if ceil else "floor")+" "+" ".join(words)))
    with tempfile.TemporaryDirectory() as directory:
        executable=Path(directory)/"upstream_oracle"
        subprocess.run(["rustc","--edition=2021","-O","-C","overflow-checks=yes",str(ROOT/"tests"/"upstream_oracle.rs"),
                        "-o",str(executable)],check=True,timeout=180,
                       env={**os.environ,"PERCOLATOR_WIDE_MATH":str(upstream)})
        oracle=subprocess.run([str(executable)],input="\n".join(x[2] for x in jobs)+"\n",
                              text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              check=True,timeout=180)
    outputs=oracle.stdout.splitlines()
    assert len(outputs)==len(jobs),"upstream result count mismatch"
    programs={}
    counts={"floor_values":0,"ceil_values":0,"ceil_none":0}
    for (ceil,case,_),line in zip(jobs,outputs):
        if ceil not in programs:
            src=ROOT/"src"/("u256_mul_div_ceil.root" if ceil else "u256_mul_div_floor_rem.root")
            c=Compiler(Program(ir.encode(project.source(src))))
            elf,_=c.build()
            programs[ceil]=(c,elf)
        c,elf=programs[ceil]
        out=simulate(c,elf,case)
        fields=line.split()
        if out["status"]:
            assert ceil and fields==["none"],"upstream checked failure mismatch"
            counts["ceil_none"]+=1
        else:
            assert fields and fields[0]=="ok","upstream unexpected failure"
            expected=[out["state"][f"result.q{i}"] for i in range(4)]
            if not ceil:expected.extend(out["state"][f"result.r{i}"] for i in range(4))
            assert [int(v) for v in fields[1:]]==expected,"upstream value mismatch"
            counts["ceil_values" if ceil else "floor_values"]+=1
    print(json.dumps({"rootbit":__version__,"compiler_commit":pin["commit"],
                      "percolator_commit":UPSTREAM_COMMIT,
                      "seed":args.seed,"requested_random_samples":args.samples,
                      "requested_digit_samples":args.digit_samples,"cases":counts,
                      "total":sum(counts.values())},indent=2))


if __name__=="__main__":
    main()

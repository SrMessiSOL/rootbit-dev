"""Compile every research kernel and verify the hashes in replay receipts.

Writes ELF artifacts to a new local directory; never deploys or submits.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from replay_wide import check_compiler


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--compiler",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    compiler=args.compiler.resolve()
    pin=check_compiler(compiler)
    sys.path.insert(0,str(compiler))
    from rb import __version__,ir,project
    from rb.compiler import Compiler
    from rb.language import Program
    expected={}
    for fname in ("results.json","results-wide.json","results-full.json","results-signed.json",
                  "results-risk.json","results-compact128.json","results-state.json","results-funding-leg.json","results-k-leg.json","results-credit.json","results-engine.json","results-reservation.json","results-lifecycle.json"):
        report=json.loads((ROOT/fname).read_text())
        for name,metrics in report["kernels"].items():
            old=expected.get(name)
            sha=metrics["elf_sha256"]
            assert not old or sha==old, f"conflicting replay receipts: {name}"
            expected[name]=sha
    sources={p.stem:p for p in (ROOT/"src").glob("*.root")}
    assert set(sources)==set(expected),f"unaccounted sources or receipts: {set(sources)^set(expected)}"
    compiled={}
    binaries={}
    for name,p in sorted(sources.items()):
        c=Compiler(Program(ir.encode(project.source(p))))
        elf,_=c.build()
        assert elf.startswith(b"\x7fELF")
        sha=hashlib.sha256(elf).hexdigest()
        assert sha==expected[name],f"ELF hash mismatch: {name}"
        compiled[name]={"bytes":len(elf),"sha256":sha,"source_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
        binaries[name]=elf
    # The caller must provide a fresh destination; all hash checks first.
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    for name,elf in binaries.items():
        (out/(name+".so")).write_bytes(elf)
    manifest={"compiler":__version__,"compiler_commit":pin["commit"],"kernels":compiled,
              "scope":"offline research only, not deployable as Percolator"}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(f"{len(compiled)} ELF binaries match replay receipts")


if __name__=="__main__":
    main()

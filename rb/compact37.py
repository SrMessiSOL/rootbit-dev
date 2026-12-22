"""Compact the pinned bounded kernel. Site numbers follow the shared layout."""
from hashlib import sha256
from .language import check
from .sbpf import Assembler, elf


def lower(a, sites):
    check(sha256(elf(a.encode_linked()[0])).hexdigest() ==
          'd3889d9f88d834d3c17ea5a59b0c894c2a3c6f647f4f85f0b5f3fd64791e155f',
          'unsupported compact37 layout')
    out = Assembler()
    remap = {}
    index = {sites[i]:i for i in (70,71,72,227,277,278,279,347,348,549,550,566,626,640,
                                   607,638,639,679,682,713,741,742)}
    for pc,ins in enumerate(a.insns):
        i = index.get(pc)
        remap[pc] = len(out.insns)
        if i == 70:
            out.branch('==',2,0,'clear_q37')
            continue
        if i in (71,72):
            continue
        if i in (227,638,639,679,682):
            # The sole power caller bounds base and exponent. r5 is dead.
            continue
        if i == 640:
            # A zero exponent also takes the even path to the loop exit.
            continue
        if i == 277:
            out.emit(0xbc,2,7,text="mov32 r2, r7")
        elif i == 279:
            out.branch('!=',7,2,'error_1',reg=True)
        elif i in (278,347,348,549,550,742):
            continue
        elif i == 607:
            remap[sites[347]] = len(out.insns)
            out.branch('>',4,14,'error_1')
            remap[pc] = len(out.insns)
            out.insns.append(ins)
        elif i == 566:
            out.jump('clear_q37')
        elif i == 626:
            out.mark('clear_q37')
            out.insns.append(a.insns[sites[549]])
            remap[pc] = len(out.insns)
            out.insns.append(ins)
        elif i in (713,741):
            # These paths preserve r5. Floor callers supplied zero and
            # the two ceiling callers consume only r0 before replacing r5.
            out.emit(0x95,text='exit')
        else:
            out.insns.append(ins)
    out.labels.update({name:remap[p] for name,p in a.labels.items()})
    out.repeat_bounds = {remap[p]:v for p,v in a.repeat_bounds.items()}
    for i,(op,d,s,off,k,t) in enumerate(out.insns):
        if op==133 and s==1:
            out.insns[i]=(op,d,s,off,out.labels[t.split()[1]]-i-1,t)
    return out

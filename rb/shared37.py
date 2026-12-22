"""Outline the identical small-divisor paths in the pinned suffix profile."""
import hashlib
import re
from .language import check
from .sbpf import Assembler, elf
from .ratio import call

BASE = 'd992def5c1b7c101614d4221d0ec871b68b111b06b0fa55768241fd6eb0a6f0e'


def outline(a):
    code, _ = a.encode_linked()
    check(hashlib.sha256(elf(code)).hexdigest() == BASE, 'unsupported shared quotient layout')
    check(a.insns[75:91] == a.insns[115:131], 'quotient mismatch')
    out = Assembler()
    positions = {}

    def copy(start, stop):
        for i in range(start, stop):
            positions[i] = len(out.insns)
            out.insns.append(a.insns[i])

    def first():
        out.insns.extend(a.insns[71:75])
        call(out, 'shortFloor37')
        out.store(1,104,5)

    # Claim falls through, so it needs no transfer or selector reload.
    copy(0,62)
    first()
    copy(94,112)
    # Withdrawal keeps the first minimum in r7 across the call.
    copy(63,71)
    first()
    out.branch('<',5,7,'error_1',reg=True)
    out.mov(6,8)
    call(out,'shortFloor37')
    out.load(2,1,10448)
    out.branch('<',5,2,'error_1',reg=True)
    out.store(1,112,5)
    copy(134,len(a.insns))
    out.mark('shortFloor37')
    # Local returns restore r6-r9. Use r8 as scratch and r5 as the result.
    # r0 (divisor), r1 (ABI), r3 and r4 (factor digits) stay live.
    rename = {5:8,7:5}
    for op,d,s,off,k,text in a.insns[75:91]:
        text=re.sub(r'\br([57])\b',lambda m:'r'+str(rename[int(m[1])]),text)
        out.emit(op,rename.get(d,d),rename.get(s,s),off,k,text)
    out.emit(0x95,text='exit')
    out.labels.update({name:positions[pc] for name,pc in a.labels.items() if pc in positions})
    out.repeat_bounds={positions[k]:v for k,v in a.repeat_bounds.items()}
    for i,(op,d,s,off,k,t) in enumerate(out.insns):
        if op==133 and s==1:
            out.insns[i]=(op,d,s,off,out.labels[t.split()[1]]-i-1,t)
    return out

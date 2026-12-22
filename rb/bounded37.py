"""Range-driven lowering restricted to the signed shared financial layout."""
from hashlib import sha256
from .language import check
from .sbpf import Assembler, elf


def bounded(a, compact=False):
    code,_ = a.encode_linked()
    check(sha256(elf(code)).hexdigest() ==
          '43017c197a4ca205a63432ef5d3d195db213d551af4ff89a5a07a97014a836f0',
          'unsupported bounded layout')
    out = Assembler()
    pos = {}
    for i, ins in enumerate(a.insns):
        pos[i] = len(out.insns)
        # A top-bit divisor needs no normalization. For smaller divisors
        # route large high limbs before the short-product cases.
        if i == 711:
            out.insns.extend([a.insns[743],a.insns[714]])
            out.branch('!=',2,0,'bounded_short')
            continue
        if i == 714:
            out.mark('bounded_short')
            continue
        if i == 743:
            continue
        if i == 128:
            # Both reserve paths start in floor mode.
            out.insns.append(a.insns[130])
        if i in (130,136):
            continue
        # Fee schedule. The multiplier k is capped by c. Its product
        # with the rate cannot exceed the already checked c * rate.
        if i == 201:
            out.mov(4,8)
        elif i == 207:
            out.mov(4,2)
        elif i == 209:
            out.alu('*',4,7,reg=True)
            out.alu('-',3,4,reg=True)
        elif 210 <= i <= 217 or i == 220:
            continue
        elif i == 225:
            out.mov(3,4)
        # price + ceil(h*h*i/10^11) fits in u64 for 24-bit h,i.
        elif i == 254:
            out.mov(0,3)
            out.alu('+',0,8,reg=True)
        elif 255 <= i <= 257:
            continue
        elif i == 258:
            out.branch('<=',0,890000000,ins[3])
        # Both swaps compute floor(y*t/(x+t)) with x > 0 and
        # x+t checked, so the quotient fits in the width of y.
        elif i in (391,448):
            continue
        else:
            out.insns.append(ins)
    out.labels.update({name:pos[pc] for name,pc in a.labels.items()})
    out.repeat_bounds={pos[k]:v for k,v in a.repeat_bounds.items()}
    for i,(op,d,s,off,k,t) in enumerate(out.insns):
        if op==133 and s==1:
            out.insns[i]=(op,d,s,off,out.labels[t.split()[1]]-i-1,t)
    if compact:
        from .compact37 import lower
        return lower(out,pos)
    return out

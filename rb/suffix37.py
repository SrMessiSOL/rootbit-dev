"""Share forward success tails in the pinned v3.7 financial profile."""
from hashlib import sha256
from .language import check
from .sbpf import Assembler


def compact(a, binary):
    check(sha256(binary).hexdigest() ==
          '988e61bfd3c92ecb0af1fa1288d2f10d6a841f4d2930cdf8319d3b390abc5d2a',
          'unrecognized suffix profile')
    # Each route names the first output slot to clear at success.
    # No output is read on these routes. Failure rolls back the account.
    routes = {105:120, 119:120, 143:120, 163:120, 217:128,
              317:136, 344:128, 397:120, 425:128, 511:144, 523:144,
              545:120, 605:144, 627:128, 669:136}
    zeros = {56,57,58,67,68,69,166,167,223,320,321,348,349,350,
             402,403,610,611,629,672}
    out = Assembler()
    pcmap = {}
    for i,row in enumerate(a.insns):
        # After the first floor we already know whether reserve d is
        # zero. Clear its output on that edge only. Both other incoming
        # paths to the general ceiling case have nonzero d.
        if i == 194:
            out.mark('emptyRight37')
            out.emit(0x7a,1,off=120,imm=0,text='clear empty reserve')
        pcmap[i] = len(out.insns)
        if i == 181:
            out.branch('==',6,0,'emptyRight37')
            continue
        if i in (198,199):
            continue
        if i in zeros or i-1 in routes:
            continue
        if i in routes:
            out.jump('clear37_' + str(routes[i]))
            continue
        if i == 690:
            out.jump('clear37_136')
            for off in (120,128,136):
                out.mark('clear37_' + str(off))
                out.emit(0x7a,1,off=off,imm=0,text=f'clear out + {off}')
            out.mark('clear37_144')
        # Hoist the common low-word copy before choosing the scale.
        # If floor(MAX/d) is 4..7, 2^61 <= d < 2^62 and the high
        # dividend limb is strictly smaller than d. Shift both by two.
        if i == 807:
            out.mov(3,0)
        if i in (810,817):
            continue
        if i == 815:
            out.branch('>',6,7,'multiply37')
            out.emit(0x67,4,imm=2,text='r4 <<= 2')
            out.emit(0x67,2,imm=2,text='r2 <<= 2')
            out.emit(0x77,3,imm=62,text='r3 >>= 62')
            out.alu('+',2,3,reg=True)
            out.emit(0x67,0,imm=2,text='r0 <<= 2')
            out.jump('ready37')
            out.mark('multiply37')
        if i == 75:
            # The original fourth input remains in the immutable input block.
            out.mov(6,0)
            out.load(0,1,10432)
            continue
        if i in (76,77):
            continue
        out.insns.append(row)
    out.labels.update({k:pcmap[v] for k,v in a.labels.items()})
    out.repeat_bounds={pcmap[k]:v for k,v in a.repeat_bounds.items()}
    for i,(op,d,s,o,k,t) in enumerate(out.insns):
        if op==133 and s==1:
            out.insns[i]=(op,d,s,o,out.labels[t.split()[1]]-i-1,t)
    return out

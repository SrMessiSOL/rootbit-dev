"""Independent structural check against the previous shared finance ELF."""
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, pack_into
import sys


def verify(before,after):
    if not __debug__:
        raise RuntimeError("enable assertions")
    assert sha256(before).hexdigest() == '43017c197a4ca205a63432ef5d3d195db213d551af4ff89a5a07a97014a836f0'
    header=bytearray(before[:120])
    pack_into('<QQ',header,96,6664,6664)
    assert len(after)==6784 and header==after[:120]
    a,b=[list(iter_unpack('<BBhi',image[120:])) for image in (before,after)]
    # Reconstruct old PCs represented by every slot in the candidate.
    dead={130,136,*range(211,218),220,256,257,391,448}
    order=[*range(128),130,*(i for i in range(128,len(a)) if i not in dead)]
    slot=order.index(711)
    order[slot:slot+4]=[743,714,711,712,713]
    order.pop(order.index(743,slot+1))
    pos={old:new for new,old in enumerate(order)}
    pos[128]=128
    fixed={201:(191,132,0,0),207:(191,36,0,0),
           209:(47,116,0,0),210:(31,67,0,0),225:(191,67,0,0),
           254:(191,48,0,0),255:(15,128,0,0)}
    for j,i in enumerate(order):
        op,regs,off,k=fixed.get(i,a[i])
        if i==258:
            regs=0
        if op==133 and regs==16:
            k=pos[i+1+k]-j-1
        elif op&7==5 and op not in (133,149):
            target={711:715,714:744,717:744}.get(i,i+1+off)
            off=pos[target]-j-1
        assert (op,regs,off,k)==b[j],(i,j,b[j])
    assert len(order)==len(b)


if __name__=='__main__':
    verify(*(Path(p).read_bytes() for p in sys.argv[1:]))
    print('bounded37 layout verified')

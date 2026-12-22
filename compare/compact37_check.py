"""Verify the linked bounded-to-compact transformation on the pinned ELF."""
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, pack_into
import sys


def verify(before,after):
    if not __debug__:
        raise RuntimeError("enable assertions")
    assert sha256(before).hexdigest()=='d3889d9f88d834d3c17ea5a59b0c894c2a3c6f647f4f85f0b5f3fd64791e155f'
    header=bytearray(before[:120])
    pack_into('<QQ',header,96,6568,6568)
    assert len(after)==6688 and header==after[:120]
    a,b=[list(iter_unpack('<BBhi',image[120:])) for image in (before,after)]
    # This checker indexes the linked control, independent of compiler labels.
    removed={71,72,218,267,336,337,536,537,625,626,627,666,669,730}
    order=[i for i in range(len(a)) if i not in removed]
    order.insert(order.index(594),336)
    order.insert(order.index(613),536)
    pos={i:j for j,i in enumerate(order)}
    assert len(b)==len(order)
    edits={70:(21,2,0,0),266:(188,114,0,0),268:(93,39,0,0),336:(37,4,0,14),
           702:(149,0,0,0),729:(149,0,0,0)}
    targets={70:536,268:618,336:618,553:536}
    for j,i in enumerate(order):
        op,reg,off,k=edits.get(i,a[i])
        if op==133 and reg==16:
            k=pos[i+1+k]-j-1
        elif op&7==5 and op not in (133,149):
            off=pos[targets.get(i,i+1+off)]-j-1
        assert b[j]==(op,reg,off,k),(i,j,b[j],op,reg,off,k)


if __name__=='__main__':
    verify(*(Path(p).read_bytes() for p in sys.argv[1:]))
    print('compact37 layout verified')

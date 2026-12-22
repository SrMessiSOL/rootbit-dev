"""Check binary control flow and pending output clears for the pinned success-tail profile."""
import hashlib
import struct
import sys
from pathlib import Path


def verify(reference, candidate):
    if not __debug__:
        raise RuntimeError("proof requires assertions")
    assert hashlib.sha256(reference).hexdigest() == '988e61bfd3c92ecb0af1fa1288d2f10d6a841f4d2930cdf8319d3b390abc5d2a'
    header=bytearray(reference[:120])
    assert len(candidate)==6976
    struct.pack_into('<QQ',header,96,len(candidate)-120,len(candidate)-120)
    assert candidate[:120]==header
    def decode(binary):
        return list(struct.iter_unpack('<BBhi',binary[120:]))
    a,b=map(decode,(reference,candidate))
    # Undo edge splitting in the old PC space. The zero edge at 168
    # reaches the new clear. The other predecessor at 174 skips it.
    assert b[181]==(122,1,120,0)
    assert b[168]==(21,6,12,0) and b[174]==(173,9,7,0)
    assert b[176]==(45,118,9,0) and b[182]==(45,120,3,0)
    def original(pc):
        assert pc!=181
        return pc if pc<181 else pc-1 if pc<186 else pc+1
    reconstructed=[]
    for pc,(op,p,off,k) in enumerate(b):
        if pc==181:
            continue
        if pc==186:
            reconstructed.extend([(85,6,1,0),(122,1,120,0)])
        if op==133 and p==16:
            k=original(pc+1+k)-original(pc)-1
        elif op&7==5 and op not in (133,149):
            target={168:181,176:185,182:185}.get(pc)
            if target is None:
                target=original(pc+off+1)
            off=target-original(pc)-1
        reconstructed.append((op,p,off,k))
    b=reconstructed
    # Check the added scale case before mapping to the common layout.
    # Both old copies of the low word move ahead of the branch. Arithmetic
    # for the new 4..7 case is proved separately in test_scale37.
    assert b[772:777]==[(197,4,28,0),(183,6,0,-1),(63,70,0,0),
                        (191,3,0,0),(37,6,6,3)]
    assert b[777:782]==a[808:810]+a[811:814]
    assert b[782:790]==[(5,0,18,0),(37,6,6,7),(103,4,0,2),(103,2,0,2),
                         (119,3,0,62),(15,50,0,0),(103,0,0,2),(5,0,11,0)]
    assert b[790:801]==a[815:817]+a[818:827]
    assert b[801:]==a[827:]
    b[772:801]=a[804:827]
    for pc in (667,668,739,742):
        op,p,off,k=b[pc]
        b[pc]=(op,p,off-6,k)
    for pc in (532,535,538):
        assert b[pc]==(133,16,0,846-pc-1)
        b[pc]=(133,16,0,840-pc-1)
    # Same wide helpers at a different address. These helpers do not read
    # account data or modify it, and sBPF restores r6..r9 on local return.
    assert a[694:]==b[662:]
    for op,p,off,imm in b[662:]:
        if op&7 in (1,2,3):
            assert (p//16 if op&7==1 else p%16)!=1
    todo=[(0,0,frozenset())]
    seen=set()
    paired=set()
    while todo:
        i,j,deferred=todo.pop()
        if (i,j,deferred) in seen:
            continue
        seen.add((i,j,deferred))
        assert 0<=i<694 and 0<=j<662
        op,p,off,k=a[i]
        new=b[j]
        if i==75:
            # r6 holds the original d, r0 the original b. The scratch r2
            # is overwritten before use on the next five straight-line slots.
            assert a[i:i+3]==[(191,98,0,0),(191,6,0,0),(191,32,0,0)]
            assert b[j:j+2]==[(191,6,0,0),(121,16,10432,0)]
            assert a[82]==(191,98,0,0)
            assert all(x[1]%16!=2 and x[1]//16!=2 for x in a[78:82])
            paired.add(j+1)
            todo.append((78,j+2,deferred))
            continue
        if new[0]==5 and op!=5:
            assert new[1]==new[3]==0 and 655<=j+1+new[2]<=658
            todo.append((i,j+1+new[2],deferred))
            continue
        if new[0]==122 and new[1]==1 and new[3]==0 and new[2] in deferred:
            todo.append((i,j+1,deferred-{new[2]}))
            continue
        if op in (122,123) and p%16==1 and a[i]!=new:
            assert off in (120,128,136) and off not in deferred
            assert (op==122 and k==0) or (i in (402,403) and p==33 and a[401]==(183,2,0,0))
            todo.append((i+1,j,deferred|{off}))
            continue
        if op==149:
            assert new==a[i] and (not deferred or i==693)
            continue
        if op==133:
            assert new[:3]==(133,16,0) and i+1+k==j+1+new[3]+32
            assert i+1+k>=694
        elif op&7==5:
            assert new[:2]==(op,p) and new[3]==k
            todo.append((i+1+off,j+1+new[2],deferred))
            if op==5:
                continue
        else:
            assert a[i]==new,(i,j,a[i],new)
            if (op==121 and p//16==1) or (op in (122,123) and p%16==1):
                assert off not in deferred
        todo.append((i+1,j+1,deferred))
    assert {j for _,j,_ in seen}|paired==set(range(662)),set(range(662))-paired-{j for _,j,_ in seen}
    return len(seen)


if __name__=='__main__':
    print(verify(*(Path(s).read_bytes() for s in sys.argv[1:])), 'paired states')

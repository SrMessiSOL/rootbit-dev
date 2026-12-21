"""Translation validation against the specific v3.5 finance certificate."""
import hashlib
from pathlib import Path
import struct
import sys
import z3 as z

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rb.helperproof import scaled_proof
from rb.sbpf import elf, JUMPS
from rb.language import check

REFERENCE='d1e20ccedc37100b888cd8b567b6b022b22f544f9a7afd63a4cc52106335b88f'


def lemmas():
    # Use unbounded integers for value bounds and explicit limb wrap.
    B=2**64
    h,l,d=z.Ints('high low divisor')
    p=h*B+l
    for mode in (0,1,2):
        total=p+(d if mode==1 else 0)
        delta=d if mode==1 else 0
        lo=z.If(l+delta>=B,l+delta-B,l+delta)
        hi=h+z.If(lo<delta,1,0)
        if mode:
            hi=hi-z.If(lo==0,1,0)
            lo=z.If(lo==0,B-1,lo-1)
        bad=z.Or(hi<0,hi>=d)
        expected=total-int(mode!=0)
        solver=z.Solver()
        solver.set(timeout=5000)
        solver.add(h>=0,l>=0,l<B,p>=0,p<=(B-1)**2,d>=0,d<B)
        solver.add(z.Or(total>=B*B,bad!=(z.Or(expected<0,expected>=d*B)),
                        z.And(z.Not(bad),hi*B+lo!=expected)))
        check(solver.check()==z.unsat,'rounding or carry counterexample')
    # On the early exit r7 = h² + cross is zero. The previous r0
    # contains only cross, which must also be zero without wrap.
    a,b=z.Ints('upper cross')
    solver=z.Solver()
    solver.add(a>=0,a<=10**18,b>=0,b<=2*10**9+1,(a+b)%B==0,b!=0)
    check(solver.check()==z.unsat,'square exit')


def validate(base, candidate, dense):
    check(hashlib.sha256(base).hexdigest()==REFERENCE,'unrecognized reference')
    scaled_proof(base,881,True)
    lemmas()
    old=list(struct.iter_unpack('<BBhi',base[120:]))
    # Independently specify the allowed edits in original PC coordinates.
    # No internal instruction of a replaced block may be a branch target.
    edits={}
    for i in (344,759,761):
        _,ds,_,_=old[i]
        check(ds&15==2 and old[i+1][:2]==(123,33),'copy pattern')
        j=i+2
        while old[j][0]==123:
            check(old[j][1]&15==1 and old[j][1]>>4!=2,'temporary reused')
            j+=1
        check(old[j][0]==191 and old[j][1]&15==2 and old[j][1]>>4!=2,'temporary live')
        edits[i]=(2,[(123,(ds&240)|1,old[i+1][2],0)])
    # Substitute r6 for the left operand of the certified base-10^9
    # product. Accumulate the commutative final sum into r6 directly.
    edits[864]=(17,[])
    product=[old[896]]
    for op,ds,off,k in old[864:880]:
        dst,src=ds&15,ds>>4
        product.append((op,(6 if dst==2 else dst)+16*(6 if src==2 else src),off,k))
    check(product[-1]==(15,96,0,0),'accumulator')
    product[-1]=(15,6,0,0)
    edits[895]=(4,product)
    edits[912]=(2,[(15,7,0,0)])
    if dense:
        for i in (244,350,388,446,474,606,630,769,792):
            check(old[i:i+2]==old[838:840]==[(183,0,0,0),(149,0,0,0)],'tail')
            edits[i]=(2,[(5,0,838-i-1,0)])
        # Checked decrement shared by strict and ceiling. The only
        # external edge inside this template goes to bad_ratio (1032).
        edits[942]=(12,[(21,5,8,0),(85,5,3,1),(15,64,0,0),(61,64,1,0),
                        (7,2,0,1),(85,0,2,0),(21,2,80,0),(23,2,0,1),(23,0,0,1)])
    pc=0
    mapping={}
    rows=[]
    while pc<len(old):
        mapping[pc]=len(rows)
        width,block=edits.get(pc,(1,[old[pc]]))
        rows.extend((pc,row) for row in block)
        pc+=width
    encoded=bytearray()
    for pos,(i,(op,ds,off,k)) in enumerate(rows):
        if dense and i==942:
            if op==21 and ds==2:check(pos+1+off==mapping[1032],'failure edge')
        elif op==5 or op&~8 in JUMPS.values():
            off=mapping[i+1+off]-pos-1
        elif op==133:
            check(ds==16,'external call')
            k=mapping[i+1+k]-pos-1
        encoded.extend(struct.pack('<BBhi',op,ds,off,k))
    check(elf(bytes(encoded))==candidate,'unexpected candidate instruction or ELF header')
    return hashlib.sha256(candidate).hexdigest()


if __name__=='__main__':
    path=Path(sys.argv[1])
    def read(key):
        return (path/key/'bin/rootbit/full.so').read_bytes()
    for name in ('speed','dense'):
        print(name,validate(read('rootbit'),read(name),name=='dense'))

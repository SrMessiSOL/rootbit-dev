"""Check relocation, exact call boundaries, and the short quotient identity."""
import hashlib
import struct
import sys
from pathlib import Path


def decode(image):
    return [(op,reg&15,reg>>4,off,k)
            for op,reg,off,k in struct.iter_unpack('<BBhi',image[120:])]


def verify(reference, candidate):
    if not __debug__:
        raise RuntimeError("enable assertions")
    assert hashlib.sha256(reference).hexdigest() == 'd992def5c1b7c101614d4221d0ec871b68b111b06b0fa55768241fd6eb0a6f0e'
    assert len(candidate)==6888
    header=bytearray(reference[:120])
    struct.pack_into('<QQ',header,96,6768,6768)
    assert candidate[:120]==header
    a,b=map(decode,(reference,candidate))
    mapping={i:i+delta for start,end,delta in
             [(0,62,0),(63,71,23),(94,112,-26),(134,857,-28)]
             for i in range(start,end)}
    for i,j in mapping.items():
        op,d,s,o,k=a[i]
        if op==133 and s==1:
            k=mapping[i+1+k]-j-1
        elif op&7==5 and op not in (133,149):
            o=mapping[i+1+o]-j-1
        assert b[j]==(op,d,s,o,k),j
    assert b[62:66]==b[94:98]==a[71:75]
    assert a[75:91]==a[115:131]
    rename={5:8,7:5}
    assert b[829:845]==[(op,rename.get(d,d),rename.get(s,s),o,k)
                        for op,d,s,o,k in a[75:91]]
    assert b[845]==(149,0,0,0,0)
    for pc in (66,98,102):
        assert b[pc]==(133,0,1,0,828-pc)
    assert b[67]==b[99]==(123,1,5,104,0)
    assert b[100:102]==[(173,5,7,530,0),(191,6,8,0,0)]
    assert b[103:106]==[(121,2,1,10448,0),(173,5,2,526,0),(123,1,5,112,0)]


def prove(reference,candidate):
    import z3 as z
    verify(reference,candidate)
    init=[z.BitVec('r%d'%i,64) for i in range(10)]

    def execute(code):
        r=init.copy()
        for op,d,s,o,k in code:
            assert o==0
            r[d]={191:lambda:r[s],63:lambda:z.UDiv(r[d],r[s]),
                  159:lambda:z.URem(r[d],r[s]),47:lambda:r[d]*r[s],
                  103:lambda:r[d]<<k,15:lambda:r[d]+r[s]}[op]()
        return r
    old=execute(decode(reference)[75:91])
    new=execute(decode(candidate)[829:845])
    # The caller uses r5, with r6-r9 restored by local return.
    assert z.eq(old[7],new[5])
    for i in (0,1,3,4):
        assert z.eq(old[i],new[i]) and z.eq(new[i],init[i])
    B=2**21
    h,l,d,q,r,u,v=z.Ints('h l d q r u v')
    a=h*B+l
    t=h*r-u*d
    w=t*B+l*r-v*d
    assert z.is_true(z.simplify((q*d+r)*a-d*(q*a+u*B+v)-w==0,som=True))
    # 0 <= r,t,w < d by Euclidean division. For a <= d the final
    # nonnegative quotient and all partial sums fit in the input width.
    assert (B*B-1)*(2*B-1)<2**64
    x,y,m,n=z.Ints('balance first second third')
    solver=z.Solver()
    solver.add(x>=0,y>=0,m>=0,n>=0,
               z.Xor(z.And(x>=y,x-y>=m,x-y-m>=n),x>=y+m+n))
    assert solver.check()==z.unsat


if __name__=='__main__':
    prove(*(Path(p).read_bytes() for p in sys.argv[1:]))
    print('shared37 checks passed')

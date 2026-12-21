"""Independent checks for the speed -> finance specialization only.

Arithmetic obligations over integers use the guarded ranges and the existing
wide-ratio contract. This is not a verifier for arbitrary sBPF programs.
"""
import struct

from .language import check
from .sbpf import elf,JUMPS


def validate(before,after):
    try:
        import z3 as z
    except ImportError as exc:
        raise ValueError('finance-opt needs z3-solver for translation checks') from exc
    from hashlib import sha256
    from .finance36 import SPEED
    check(sha256(before).hexdigest()==SPEED,'uncertified reference')
    old=list(struct.iter_unpack('<BBhi',before[120:]))
    code=list(struct.iter_unpack('<BBhi',after[120:]))
    check(elf(after[120:])==after and len(code)==973,'finance ELF layout')
    checks=[]
    def prove(name,assumptions,goal):
        solver=z.Solver()
        solver.set(timeout=120000)
        solver.add(*assumptions,z.Not(goal))
        result=solver.check()
        check(result==z.unsat,f'{name}: {result}')
        checks.append(name)

    # Outside the replaced blocks every edge must still reach its original
    # instruction, including local calls and the backward power-loop edge.
    mapping={}
    for start,end,target in ((0,27,0),(50,52,27),(56,190,34),(192,208,169),
                             (209,216,185),(222,229,197),(230,236,205),
                             (240,242,212),(244,246,214),(248,351,221),
                             (29,50,325),(353,636,346),(768,len(old),715)):
        mapping.update({i:target+i-start for i in range(start,end)})
    destinations={**mapping,221:195}
    for i,j in mapping.items():
        op,ds,off,k=old[i]
        if op==5 or op&~8 in JUMPS.values():
            off=destinations[i+off+1]-j-1
        elif op==133:
            k=destinations[i+k+1]-j-1
        check((op,ds,off,k)==code[j],f'changed instruction at {j}')

    # Explore the actual selector tree for every u64, including out-of-domain
    # values. Both swap selectors intentionally enter the same block.
    selector=z.Int('selector')
    entries=[806,442,34,468,468,169,600,624,221,715,325,346,738,384,784]
    def dispatch(pc,depth):
        if pc in entries:return pc
        check(depth<9 and 0<=pc<len(code),'dispatch cycle or invalid target')
        op,ds,off,k=code[pc]
        check(off>=0,'backward dispatch')
        if op==5:return dispatch(pc+1+off,depth+1)
        check(ds==4 and op in (21,37,181),'selector test')
        test={21:selector==k,37:selector>k,181:selector<=k}[op]
        return z.If(test,dispatch(pc+1+off,depth+1),dispatch(pc+1,depth+1))
    expected=806
    for i,target in enumerate(entries):
        expected=z.If(selector==i,target,expected)
    prove('dispatch',[selector>=0,selector<2**64],dispatch(29,0)==expected)

    # Liquidity joins. r0 is the second floor, the minimum is held at -24.
    check(code[192:197]==[(121,162,-24,0),(61,32,1,0),(123,10,-24,0),
                          (121,21,10448,0),(121,162,-24,0)],'minimum or threshold')
    check(code[204]==(123,1,112,0) and code[211]==(123,1,120,0),'ceil stores')
    m,e,r,a,q=z.Ints('minted supply reserve deposit ceil')
    # m <= floor(a*e/r), with r=0 contributing zero to the numerator.
    # q is the least integer greater than or equal to m*r/e.
    prove('both reserve ceilings',[m>=0,e>0,r>=0,a>=0,m*r<=a*e,
          (q-1)*e<m*r,m*r<=q*e],z.And(q>=0,q<=a))

    # Constants below are checked against the encoded instructions, not the
    # optimizer's module globals. These small templates cover the new block.
    D,S,C=30000000000,1073000000000000,793100000000000
    M,R=2**64,2**27
    maximum=91492610144
    bound=(maximum-maximum//20)*10000//10225
    def constant(pc):
        op,ds,off,lo=code[pc]
        high=code[pc+1]
        check(op==24 and off==0 and high[:3]==(0,0,0),'wide immediate')
        return ds,(lo%2**32)+(high[3]%2**32)*2**32
    check(constant(626)==(2,maximum) and constant(664)==(4,D) and
          constant(667)==(2,D*S//R) and constant(676)==(7,S-1) and
          constant(680)==(2,C) and constant(684)==(8,D*C//(S-C)+1),'price constants')
    check(code[629:638]==[(189,144,1,0),(191,144,0,0),(191,5,0,0),
          (191,2,0,0),(55,2,0,20),(31,32,0,0),(191,8,0,0),
          (39,8,0,10000),(55,8,0,10225)],'budget arithmetic')
    fees=[(191,134,0,0)]
    for rate in (195,30):
        fees.extend([(191,131,0,0),(39,3,0,rate),(7,3,0,9999),
                     (55,3,0,10000),(15,54,0,0)])
    for pc in (638,651,686):
        check(code[pc:pc+11]==fees,'independent fee rounding')
    for pc in (649,662):
        check(code[pc:pc+2]==[(189,6,663-pc,0),(23,8,0,1)],'fee correction')
    check(code[666]==(15,132,0,0) and code[669:676]==[
        (191,35,0,0),(63,66,0,0),(159,67,0,0),(39,2,0,R),
        (39,3,0,R),(7,3,0,D*S%R),(63,67,0,0)],'radix decomposition')
    check(code[678:680]==[(31,39,0,0),(31,55,0,0)] and
          code[682:684]==[(189,39,3,0),(191,39,0,0)],'price cap')
    check(code[697:715]==[(45,6,108,0),(31,96,0,0),(37,0,106,2),
        (191,96,0,0),(55,0,0,19),(15,96,0,0),(189,80,1,0),
        (191,80,0,0),(191,3,0,0),(55,3,0,20),(31,9,0,0),
        (123,113,104,0),(123,1,112,0),(123,49,120,0),(123,97,128,0),
        (123,145,136,0),(183,0,0,0),(149,0,0,0)],'purchase settlement')

    budget,spent,x=z.Ints('budget spent x')
    cash=budget-budget/20
    base=cash*10000/10225
    prove('principal and fee bounds',[budget>=10000000,budget<=maximum],
          z.And(base>=3,base<=bound,base*195+9999<M,3*base<M,cash*10000<M))
    # If the first correction is unnecessary, recomputing the same fees
    # cannot change the second test. Otherwise execute both decrements.
    h,l,u,v=z.Ints('highQuot highRem lowQuot lowRem')
    den=D+x
    price=S-1-(h*R+u)
    division=[x>=1,x<=bound,h>=0,u>=0,l>=0,l<den,v>=0,v<den,
              D*S//R==h*den+l,l*R+D*S%R==u*den+v]
    # Polynomial identity plus remainder bounds characterize strict division.
    prove('two-digit division',division,z.And(l*R+D*S%R<M,h*R+u<M,
          x*S-1==price*den+(den-1-v),den-1-v>=0,den-1-v<den))
    # Eliminate x*y before integer solving. For the strict price y the
    # positive remainder gap is at most den. The two polynomial equalities
    # reduce the inverse floor condition to a linear interval for this gap.
    y,gap=z.Ints('uncapped gap')
    residue=x*S-y*den
    for delta in (x*(S-y)-D*y-residue,
                  D*y-(x-1)*(S-y)-(S-y-residue),
                  (y+1)*den-x*S-(den-residue)):
        check(z.is_true(z.simplify(delta==0,som=True)),'inverse identity')
    prove('inverse before cap',[x>=1,x<=bound,y>=0,y<=C,gap>0,gap<=den],
          z.And(S-y>0,S-y-gap>=0,gap>0))
    check(0<C<S and D*C//(S-C)+1<=bound,'capped inverse')
    used=z.If(spent+spent/19>budget,budget,spent+spent/19)
    prove('used debit',[budget>=10000000,budget<=maximum,spent>=0,spent<=cash],
          z.And(used>=0,used<=budget,used-used/20==spent,spent+spent/19<M))
    return checks

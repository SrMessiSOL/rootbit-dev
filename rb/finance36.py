"""Experimental, layout-specific post-link pass for the certified finance ELF.

PCs are coordinates in the speed build. Any codegen change invalidates the
input digest and requires a new review of the cuts. No fallback substitution.
"""
from hashlib import sha256
from .language import check
from .sbpf import Assembler, elf, JUMPS

SPEED='3b33a1f676e32c6a5f01ca670bfdfdc6d873008393326ae9a5d7158c04537fd5'
D=30_000_000_000
S=1_073_000_000_000_000
CAP=793_100_000_000_000
LIMIT=D*CAP//(S-CAP)+1
RADIX=1<<27


def fee(a):
    # r8 principal, r6 principal plus two independently rounded fees.
    a.mov(6,8)
    for rate in (195,30):
        a.mov(3,8)
        a.alu('*',3,rate)
        a.alu('+',3,9999)
        a.alu('/',3,10000)
        a.alu('+',6,3,reg=True)


def purchase(a):
    # The entry guards bound min(a,b) by 91492610144.
    a.branch('<=',0,9,'budget',reg=True)
    a.mov(0,9)
    a.mark('budget')
    a.mov(5,0)
    a.mov(2,0)
    a.alu('/',2,20)
    a.alu('-',0,2,reg=True)
    a.mov(8,0)
    a.alu('*',8,10000)
    a.alu('/',8,10225)
    # The second correction can be skipped when the first already fits.
    for _ in range(2):
        fee(a)
        a.branch('<=',6,0,'settle',reg=True)
        a.alu('-',8,1)
    a.mark('settle')
    # floor((x*S-1)/(D+x)) = S-1-floor(D*S/(D+x)).
    # Two radix digits suffice, even for the largest permitted divisor.
    a.const(4,D)
    a.alu('+',4,8,reg=True)
    high,low=divmod(D*S,RADIX)
    a.const(2,high)
    a.mov(3,2)
    a.alu('/',2,4,reg=True)
    a.alu('%',3,4,reg=True)
    a.alu('*',2,RADIX)
    a.alu('*',3,RADIX)
    a.alu('+',3,low)
    a.alu('/',3,4,reg=True)
    a.const(7,S-1)
    a.alu('-',7,2,reg=True)
    a.alu('-',7,3,reg=True)
    a.const(2,CAP)
    a.branch('<=',7,2,'priced',reg=True)
    a.mov(7,2)
    a.const(8,LIMIT)
    a.mark('priced')
    fee(a)
    a.branch('>',6,0,'error_1',reg=True)
    a.alu('-',0,6,reg=True)
    a.branch('>',0,2,'error_1')
    a.mov(0,6)
    a.alu('/',0,19)
    a.alu('+',0,6,reg=True)
    a.branch('<=',0,5,'used',reg=True)
    a.mov(0,5)
    a.mark('used')
    a.mov(3,0)
    a.alu('/',3,20)
    a.alu('-',9,0,reg=True)
    for slot,reg in enumerate((7,0,3,6,9)):
        a.store(1,104+slot*8,reg)
    a.finish(0)


def specialize(c, binary):
    check(sha256(binary).hexdigest()==SPEED,'finance-opt requires the validated v3.6 finance layout')
    old=c.insns
    a=Assembler()
    locations={}
    def copy(start,end):
        for i in range(start,end):
            locations[i]=len(a.insns)
            a.insns.append(old[i])
    copy(0,27)
    copy(50,52)
    # Balance the selector tree including malformed selectors 0 and >14.
    def test(op,value,target):
        a.branch(op,4,value,target)
    test('>',7,'high')
    test('>',4,'middle')
    test('>',2,'L105')
    test('==',1,'L103')
    test('==',0,'error_1')
    copy(56,190)
    a.mark('middle')
    test('>',5,'six')
    copy(192,208)
    # Defer the threshold reload to the join. The second floor result
    # already lives in r0. Reset r5 even if the first call was skipped.
    copy(209,216)
    a.load(2,10,-24)
    a.branch('>=',0,2,'minimum',reg=True)
    a.store(10,-24,0)
    a.mark('minimum')
    locations[221]=len(a.insns)
    a.load(5,1,10448)
    a.insns.append(old[221])
    copy(222,229)
    a.store(1,112,0)
    copy(230,236)
    a.store(1,120,0)
    copy(240,242)
    copy(244,246)
    a.mark('six')
    test('==',6,'L107')
    a.jump('L108')
    a.mark('high')
    test('>',11,'L117')
    test('>',9,'ten')
    test('==',9,'L110')
    copy(248,351)
    a.mark('ten')
    test('==',11,'L111')
    copy(29,50)
    copy(353,636)
    purchase(a)
    copy(768,len(old))
    for name,index in c.labels.items():
        if index in locations:a.labels[name]=locations[index]
    # Relocate symbolic local calls and preserve bounded back-edge metadata.
    a.repeat_bounds={locations[k]:v for k,v in c.repeat_bounds.items()}
    for i,(op,d,s,o,k,t) in enumerate(a.insns):
        if op==133 and s==1:
            a.insns[i]=(op,d,s,o,a.labels[t.split()[1]]-i-1,t)
        if isinstance(o,str):check(o in a.labels,'unmapped branch '+o)
    c.insns=a.insns
    c.labels=a.labels
    c.repeat_bounds=a.repeat_bounds
    c.sections=[('specialized finance',0),('shared wide arithmetic',a.labels['power'])]
    code,listing=a.encode_linked()
    from .financecheck import validate
    candidate=elf(code)
    c.finance_checks=validate(binary,candidate)
    if getattr(c,"finance_next",False):
        from .final36 import lower
        return lower(c,candidate)
    return candidate,listing

"""Second pass for the pinned financial program, separate from generic lowering."""
from hashlib import sha256
from .language import check
from .sbpf import Assembler,elf
from .ratio import call

BASE='7b0d03a1e6b900814d9453afa54d1f3c75e2746cfe3cd52cc88940369405a4b0'
ERR='error_1'


def supplies(a):
    # r9 and r0 hold the two floor results. For the winning reserve
    # 0 < r <= e, ceil(floor(deposit*e/r)*r/e) is exactly deposit.
    a.branch('==',8,0,'onlyB')
    a.mov(2,9)
    a.mov(3,7)
    a.mov(4,8)
    a.const(5,0)
    call(a,'ratio')
    a.branch('!=',5,0,ERR)
    a.mov(9,0)
    a.branch('==',6,0,'winnerA')
    a.jump('floorB')
    a.mark('onlyB')
    a.const(9,-1)
    a.mark('floorB')
    a.load(2,1,10416)
    a.mov(3,7)
    a.mov(4,6)
    a.const(5,0)
    call(a,'ratio')
    a.branch('!=',5,0,ERR)
    a.branch('<',9,0,'winnerA',reg=True)
    a.mov(9,0)
    a.branch('>',6,7,'both',reg=True)
    a.load(0,1,10416)
    a.store(1,120,0)
    a.const(6,0)
    a.jump('ceilA')
    a.mark('winnerA')
    a.branch('>',8,7,'both',reg=True)
    a.load(0,1,10408)
    a.store(1,112,0)
    a.jump('ceilB')
    a.mark('both')
    # Mark an empty second reserve explicitly before skipping division.
    a.branch('!=',6,0,'ceilA')
    a.const(0,0)
    a.store(1,120,0)
    a.mark('ceilA')
    for reg,slot in ((8,112),(6,120)):
        if reg==6:
            a.branch('==',6,0,'mint')
            a.mark('ceilB')
        a.mov(2,9)
        a.mov(3,reg)
        a.mov(4,7)
        a.const(5,1)
        call(a,'ratio')
        a.branch('!=',5,0,ERR)
        a.store(1,slot,0)
    a.mark('mint')
    a.load(5,1,10448)
    a.branch('==',9,0,ERR)
    a.branch('<',9,5,ERR,reg=True)
    a.store(1,104,9)
    a.finish(0)


def swaps(a):
    def reg(op,d,s):a.alu(op,d,s,reg=True)
    def guard(op,d,s):a.branch(op,d,s,ERR,reg=True)
    def gross():
        a.mov(4,8)
        reg('+',4,3)
        guard('<',4,3)
        a.mov(2,6)
        a.const(5,0)
        call(a,'ratio')
        a.branch('!=',5,0,ERR)
        a.load(2,1,10416)
        guard('>=',0,2)
    # x and y are already checked nonzero. Compute the rate after the
    # optional call so neither rate nor input amount needs a frame slot.
    a.mov(3,7)
    a.branch('==',4,3,'fees')
    gross()
    a.mov(6,0)
    a.mov(3,0)
    a.load(5,1,10448)
    a.mark('fees')
    a.mov(4,5)
    a.alu('/',4,2)
    a.branch('<=',4,2500000,'extra')
    a.const(4,2500000)
    a.mark('extra')
    a.branch('<=',5,10000000,'split')
    a.mov(2,5)
    a.alu('-',2,10000000)
    a.alu('/',2,10)
    reg('+',4,2)
    a.mark('split')
    # Split amount once for both independently rounded rates.
    B=10**9
    a.mov(0,3)
    a.alu('/',0,B)
    a.mov(2,3)
    a.alu('%',2,B)
    a.store(10,-24,7)
    for rate in (5,4):
        a.mov(7,2)
        reg('*',7,rate)
        a.alu('+',7,B-1)
        a.alu('/',7,B)
        reg('*',rate,0)
        reg('+',rate,7)
    guard('>=',5,3)
    reg('-',3,5)
    a.store(1,136,4)
    reg('-',5,4)
    a.load(4,1,10456)
    a.mov(2,5)
    a.alu('/',2,10000)
    a.mov(0,5)
    a.alu('%',0,10000)
    reg('*',2,4)
    reg('*',0,4)
    a.alu('/',0,10000)
    reg('+',2,0)
    reg('-',5,2)
    a.store(1,128,5)
    a.load(4,1,10400)
    a.branch('==',4,4,'outputFee')
    a.mov(7,2)
    reg('+',9,3)
    guard('<',9,3)
    reg('+',9,7)
    guard('<',9,7)
    gross()
    a.branch('==',0,0,ERR)
    a.store(1,104,0)
    reg('-',2,0)
    a.store(1,112,9)
    a.store(1,120,2)
    a.finish(0)
    a.mark('outputFee')
    a.load(7,10,-24)
    reg('+',9,7)
    guard('<',9,7)
    a.load(0,1,10416)
    reg('-',0,6)
    reg('+',0,2)
    guard('<',0,2)
    a.store(1,104,3)
    a.store(1,112,9)
    a.store(1,120,0)
    a.finish(0)


def lower(c,base):
    check(sha256(base).hexdigest()==BASE,'unexpected finance profile')
    a=Assembler()
    mapping={}
    def copy(lo,hi):
        for i in range(lo,hi):
            mapping[i]=len(a.insns)
            a.insns.append(c.insns[i])
    copy(0,27)
    a.branch('!=',4,10,'other')
    copy(27,28)
    copy(325,346)
    a.mark('other')
    copy(27,31)
    copy(32,33)
    copy(31,32)
    copy(33,174)
    mapping[174]=len(a.insns)
    supplies(a)
    copy(216,324)
    mapping[324]=len(a.insns)
    copy(346,442)
    # The allowance flag can be committed once after the predicate.
    mapping[442]=len(a.insns)
    copy(443,458)
    a.branch('>=',6,9,'empty',reg=True)
    a.alu('-',9,6,reg=True)
    a.jump('balance')
    a.mark('empty')
    a.const(9,0)
    a.mark('balance')
    a.store(1,112,9)
    a.branch('>',7,9,'flag',reg=True)
    a.const(2,1)
    a.mark('flag')
    a.store(1,120,2)
    copy(466,482)
    swaps(a)
    copy(600,len(c.insns))
    for name,i in c.labels.items():
        if i in mapping:a.labels[name]=mapping[i]
    a.repeat_bounds={mapping[i]:v for i,v in c.repeat_bounds.items()}
    for i,(op,d,s,o,k,t) in enumerate(a.insns):
        if op==133 and s==1:a.insns[i]=(op,d,s,o,a.labels[t.split()[1]]-i-1,t)
        if isinstance(o,str):check(o in a.labels,'unknown label '+o)
    c.insns,c.labels,c.repeat_bounds=a.insns,a.labels,a.repeat_bounds
    c.sections=[('finance',0),('wide',a.labels['power'])]
    code,listing=a.encode_linked()
    result=elf(code)
    from .checked36 import validate
    validate(c.p,base,result)
    if getattr(c,"finance_trim",False):
        from .trim36 import lower as trim
        return trim(c,result)
    return result,listing

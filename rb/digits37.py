"""Optional radix-2^16 suffix for unsigned division after the wide overflow test."""
from .sbpf import Assembler


def digits(a, fallback, done):
    # hi:lo = r2:r0, denominator = r4. Caller has proved 0 < hi < d.
    # When hi fits 32 bits the first partial dividend fits a register.
    # Each remainder fits 48 bits so appending 16 more bits is exact.
    a.branch('>=',2,9,fallback,reg=True)  # r9 = 2**32
    a.mov(3,4)
    a.emit(0x77,3,imm=48,text='r3 >>= 48')
    a.branch('!=',3,0,fallback)
    a.emit(0x67,2,imm=32,text='r2 <<= 32')
    a.mov(3,0)
    a.emit(0x77,3,imm=32,text='r3 >>= 32')
    a.alu('+',2,3,reg=True)
    a.mov(6,2)
    a.alu('/',6,4,reg=True)
    for last in (False,True):
        a.alu('%',2,4,reg=True)
        a.emit(0x67,2,imm=16,text='r2 <<= 16')
        if last:
            a.alu('&',0,65535)
            a.alu('+',0,2,reg=True)
            a.alu('/',0,4,reg=True)
            a.emit(0x67,6,imm=16,text='r6 <<= 16')
            a.alu('+',0,6,reg=True)
        else:
            a.mov(3,0)
            a.emit(0x77,3,imm=16,text='r3 >>= 16')
            a.alu('&',3,65535)
            a.alu('+',2,3,reg=True)
            a.mov(3,2)
            a.alu('/',3,4,reg=True)
            a.emit(0x67,6,imm=16,text='r6 <<= 16')
            a.alu('+',6,3,reg=True)
    if done is None:
        a.const(5,0)
        a.emit(0x95,text='exit')
    else:
        a.jump(done)


def lower(c,binary):
    from hashlib import sha256
    from .language import check
    from .sbpf import elf
    from .ratio import call
    check(sha256(binary).hexdigest()=='6b81a11393909280082b283fcf258cb9f1baa951ff0026177559977079ef9986'
          and elf(c.encode_linked()[0])==binary,'unsupported v3.7 finance layout')
    a=Assembler()
    relocated={}
    for i,row in enumerate(c.insns):
        if 106<i<190 or 840<i<855 or i in (247,248):continue
        relocated[i]=len(a.insns)
        if any(start<=i<start+11 for start in (594,607,620)):
            if i in (594,607,620):
                call(a,'spend37')
            continue
        # Spend stays in r2 through the trials. Only the winning amount
        # must survive the pricing block, which overwrites r2.
        if i in (605,618):
            a.branch('<=',2,0,'settle',reg=True)
            continue
        if i==631:a.mov(6,2)
        # A nonzero reserve R bounds minted by floor(amount*e/R).
        # Thus ceil(minted*R/e) <= amount. For R=0 the result is zero.
        # e>0 was checked at 193. The floor overflow checks remain.
        if i in (231,239):continue
        if i==224:
            a.emit(0x7a,1,off=120,imm=0,text='store constant')
            continue
        if i in (225,675):continue
        if i==676:
            a.branch('==',0,0,'periodCap37')
            continue
        if i==681:a.mark('periodCap37')
        # Dispatch vesting before the remaining high selectors.
        if i in (251,252):
            a.insns.append(c.insns[503-i])
            continue
        # Reuse the common rent multiplier. Its maximum is 2*(2**32-1).
        if i==359:a.alu('*',7,5,reg=True)
        if i in (362,366):continue
        # The first successful floor call leaves r5 at zero. The
        # zero-reserve arm skips that call and must initialize it here.
        if i==196:a.const(5,0)
        if i==209:continue
        if i==52:
            a.branch('>',4,4,'withdraw37')
            continue
        if i==190:
            a.mark('other57')
            a.branch('==',4,7,'purchase37')
            continue
        if i==580:a.mark('purchase37')
        if 556<=i<561:continue
        if i==561:
            a.mark('large6')
            # Preserve the short divider when d < 2^48. Above that
            # cutoff normalize the common numerator and denominator once.
            a.branch('<',2,64,'scaled6')
            a.const(2,-1)
            a.alu('/',2,6,reg=True)
            a.alu('*',6,2,reg=True)
            a.alu('*',9,2,reg=True)
            a.mark('scaled6')
        if i==65:
            a.jump('short37')
            a.mark('withdraw37')
            a.branch('!=',4,6,'other57')
            a.insns.extend(c.insns[556:561])
            a.mov(2,6)
            a.emit(0x77,2,imm=42,text='r2 >>= 42')
            a.branch('!=',2,0,'large6')
            a.mov(2,6)
            a.mov(6,0)
            a.mov(0,2)
            a.mark('short37')
        if i==86:
            a.load(5,1,10400)
            a.branch('==',5,6,'second6')
        if i==106:
            # Withdrawals share the first short quotient. The second
            # reserve need not be bounded by supply, so split it again.
            a.mark('second6')
            a.load(5,1,10440)
            a.branch('<',7,5,'error_1',reg=True)
            a.mov(6,8)
            a.insns.extend(c.insns[69:85])
            a.load(5,1,10448)
            a.branch('<',7,5,'error_1',reg=True)
            a.store(1,112,7)
            a.finish(0)
            relocated[i]=len(a.insns)
            # Both factors a and d-y are <= d. Each floor fits, even for
            # a full-width x. The shared helper preserves r6..r9 and r1.
            a.mov(7,0)
            a.alu('-',0,8,reg=True)
            a.mov(8,0)
            a.const(2,-1)
            a.alu('/',2,7,reg=True)
            a.alu('*',7,2,reg=True)
            a.alu('*',9,2,reg=True)
            for src,off in [(6,104),(8,112)]:
                a.mov(2,9)
                a.mov(3,src)
                a.mov(4,7)
                if src==6:a.const(5,0)
                call(a,'ratio')
                # Bounds prove a*src/d fits. Ratio returns r5=0.
                a.store(1,off,0)
            a.finish(0)
            continue
        if i==840:
            # hi >= 2^32 implies d > 2^32 after the overflow guard.
            # Otherwise all d < 2^48 are handled by the digit path.
            digits(a,'wide37',None)
            a.mark('wide37')
            continue
        if i==855:
            # A negative signed denominator is already normalized.
            a.emit(0xc5,4,off='ready37',imm=0,text='if signed r4 < 0 goto ready37')
        if i==857:
            # With 2 <= floor(MAX/d) <= 3, doubling normalizes d.
            # Shift the two-word dividend with one explicit carry.
            a.branch('>',6,3,'general37')
            a.alu('+',4,4,reg=True)
            a.alu('+',2,2,reg=True)
            a.mov(3,0)
            a.emit(0x77,3,imm=63,text='r3 >>= 63')
            a.alu('+',2,3,reg=True)
            a.alu('+',0,0,reg=True)
            a.jump('ready37')
            a.mark('general37')
            continue
        if i==871:a.mark('ready37')
        # MOV32 is zero-extending on sBPFv3.
        if i in (812,815,863):
            dst,src={812:(6,2),815:(7,3),863:(7,0)}[i]
            a.emit(0xbc,dst,src,text=f'mov32 r{dst}, r{src}')
            continue
        if i in (813,816,864):continue
        if i in (566,573):
            # Withdrawal a <= d and d > 0 imply success for both floors.
            continue
        if getattr(c,'zero_entry37',False):
            # Only for a runtime guaranteeing a fresh zeroed r0.
            if i==20:continue
            if i==27:a.load(3,1,10416)
            if i in (29,30):
                op,d,s,o,k,t=row
                row=(op,d,3,o,k,t.replace('r0','r3'))
            if i==45:continue
            if i==50:a.load(0,1,10416)
        a.insns.append(row)
    # All three fee trials use r8 for principal. The callee writes only
    # caller-saved r2 and r3. Preserve the original cash in r0.
    a.mark('spend37')
    a.mov(2,8)
    for rate in (195,30):
        a.mov(3,8)
        a.alu('*',3,rate)
        a.alu('+',3,9999)
        a.alu('/',3,10000)
        a.alu('+',2,3,reg=True)
    a.emit(0x95,text='exit')
    for name,pc in c.labels.items():
        if pc in relocated:a.labels[name]=relocated[pc]
    a.repeat_bounds={relocated[k]:v for k,v in c.repeat_bounds.items() if k in relocated}
    for i,(op,d,s,o,k,t) in enumerate(a.insns):
        if op==133 and s==1:
            a.insns[i]=(op,d,s,o,a.labels[t.split()[1]]-i-1,t)
    code,listing=a.encode_linked()
    if getattr(c, 'suffix37', False):
        from .suffix37 import compact
        a=compact(a,elf(code))
        if getattr(c, 'shared37', False):
            from .shared37 import outline
            a=outline(a)
            if getattr(c,"bounded37",False):
                from .bounded37 import bounded
                a=bounded(a,getattr(c,"compact37",False))
        code,listing=a.encode_linked()
    c.insns,c.labels,c.repeat_bounds=a.insns,a.labels,a.repeat_bounds
    c.sections=[('finance37',0),('wide',a.labels['power'])]
    return elf(code),listing

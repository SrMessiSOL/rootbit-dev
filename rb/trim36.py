"""Opt-in second-stage lowering for a single reviewed finance-next layout."""
from hashlib import sha256
from .language import check
from .sbpf import Assembler, elf

BASE = '42aadda547d82c7953606b82fe984b2aac8dce266d83b08f9d20b9fbccddd084'


def prove():
    import z3 as z
    from .checked36 import prove as theorem
    x, y = z.BitVecs('left right',64)
    theorem(z.ULT(x+y, x) == z.ULT(x+y, y))
    # A capped purchase settles on precisely the same principal. The
    # provisional quotient can exceed the cap by one, so use the fee test.
    budget = z.Int('budget')
    cash = budget-budget/20
    principal = cash*10000/10225
    def spend(v):
        return v+(v*195+9999)/10000+(v*30+9999)/10000
    corrected = principal
    for _ in range(2):
        corrected = z.If(spend(corrected)>cash, corrected-1, corrected)
    limit = 85005359057
    theorem(z.Implies(z.And(budget>=10000000, budget<=91492610144),
                       z.And(principal<=limit+1, corrected>=1, corrected<=limit)))
    # On the saturation branch floor((x*S-1)/(D+x)) > cap.
    v = z.Int('principal')
    theorem(z.Implies(z.And(v>=1,v<=limit,
            v*1073000000000000-1 >= 793100000000001*(30000000000+v)),v==limit))


def lower(c, base):
    check(sha256(base).hexdigest()==BASE and elf(c.encode_linked()[0])==base,
          'unrecognized finance-next input')
    prove()
    a = Assembler()
    compact = getattr(c,'finance_compact',False)
    relocated = {}
    # Only stores dominated by the zero initialization at slot 51.
    zero = {57,58,59,192,193,254,357,358,359,395,396,397,582,583,584,
            697,698,699,700,701,720,766,767}

    def copy(start, stop):
        for i in range(start,stop):
            relocated[i] = len(a.insns)
            if compact:
                # Delay f until the paths that consume it. Liquidity
                # already reloads the threshold after its last call.
                if i in (25,51):
                    continue
                if i in (28,251,478):
                    a.load(5,1,10448)
                if i in zero:
                    op,dst,src,off,_,_ = c.insns[i]
                    check((op,dst,src)==(123,1,2),'unexpected zero store')
                    a.emit(0x7a,1,off=off,text=f'st64 [r1+{off}], 0')
                    continue
                if i==453:
                    a.const(2,0)
                if i==195:
                    a.branch('!=',8,0,'deposit_a')
                    continue
                if i==198:
                    a.mark('deposit_a')
                if i==197:
                    a.const(9,-1)
                    a.jump('floorB')
                    continue
                if i in (206,207):
                    continue
                # Materialize the unweighted sum first, then consume
                # each operand in place. r2 already holds the checked g.
                if i==414:
                    a.mov(3,9)
                    for reg in (0,8,6):
                        a.alu('+',3,reg,reg=True)
                    a.alu('*',3,2500)
                    for reg,scale in ((9,720),(0,2400),(8,6690),(6,4800)):
                        a.alu('*',reg,scale)
                        a.alu('+',2,reg,reg=True)
                if 414<=i<=424 or i in (429,430) or 433<=i<=437:
                    continue
                if i==439:
                    a.alu('+',8,3,reg=True)
                    continue
                if i==440:
                    a.const(7,1099511627775)
                    continue
                if i==441:
                    continue
                if i==442:
                    a.branch('<=',8,7,'L9',reg=True)
                    continue
                if i==443:
                    a.mov(8,7)
                    continue
                if i==444:
                    a.store(1,104,2)
                    continue
                if i==445:
                    a.alu('+',2,1)
                    continue
                if i==447:
                    a.alu('/',8,2,reg=True)
                    continue
                # The only subsequent use of the capped size is a zero test.
                if i==736:
                    continue
                if i==737:
                    a.branch('<=',8,67108864,'capped_size')
                    continue
                if i==738:
                    a.const(8,67108864)
                    continue
                if i==739:
                    a.mark('capped_size')
                    a.store(1,112,8)
                    continue
                # Tip can multiply directly by units at r0.
                if i==734:
                    continue
                # Literal one replaces temporary flag registers.
                if i in (389,781):
                    a.emit(0x7a,1,off=120 if i==389 else 104,imm=1,text='store flag 1')
                    continue
                if i in (390,782):
                    continue
                # All eight local ratio calls use floor or ceiling.
                if 864<=i<870:
                    continue
            a.insns.append(c.insns[i])
    # Fee schedule: the successful predecessor already holds the quotient.
    copy(0,282)
    copy(286,303)
    copy(305,352)  # power reads r2 and r3, never the discarded r4
    a.store(1,120,0)
    copy(354,375)
    copy(376,377)
    a.store(1,112,2)
    # Rent: all three accepting paths share one flag write.
    a.branch('==',8,0,'rent_ok')
    a.branch('>=',8,2,'rent_ok',reg=True)
    copy(386,389)
    a.mark('rent_ok')
    copy(389,482)
    # Preserve the old addend in the other register for carry detection.
    for dst,src in ((8,9),(6,0)):
        a.alu('+',dst,src,reg=True)
        a.branch('<',dst,src,'error_1',reg=True)
    copy(490,519)
    copy(520,526)
    a.alu('*',2,4,reg=True)
    a.alu('+',2,999999999)
    a.alu('/',2,1000000000)
    copy(530,531)
    a.alu('+',4,2,reg=True)
    copy(532,549)
    copy(550,552)
    a.alu('+',9,2,reg=True)
    a.branch('<',9,2,'error_1',reg=True)
    copy(554,570)
    relocated[570]=len(a.insns)
    a.load(7,1,10440)  # immutable deposit instead of a spill
    copy(571,646)
    # Only the second decrement leaves the cached fee stale. Price
    # arithmetic preserves r6. The capped principal is proved above.
    copy(668,679)
    copy(646,666)
    relocated[668]=len(a.insns)
    copy(679,748)
    relocated[748]=len(a.insns)
    # Budget: r6 already contains the original fee operand.
    a.alu('*',6,0 if compact else 4,reg=True)
    copy(750,751)
    a.branch('<=',6,2,'L85',reg=True)
    copy(752,754)
    relocated[754]=len(a.insns)
    a.alu('+',6,999999)
    a.alu('/',6,1000000)
    copy(757,len(c.insns))
    for name,pc in c.labels.items():
        if pc in relocated:
            a.labels[name]=relocated[pc]
    a.repeat_bounds={relocated[k]:v for k,v in c.repeat_bounds.items()}
    for pc,(op,d,s,o,k,text) in enumerate(a.insns):
        if op==133 and s==1:
            a.insns[pc]=(op,d,s,o,a.labels[text.split()[1]]-pc-1,text)
        if isinstance(o,str):
            check(o in a.labels,'lost branch destination '+o)
    code,listing=a.encode_linked()
    c.insns,c.labels,c.repeat_bounds=a.insns,a.labels,a.repeat_bounds
    c.sections=[('trim finance',0),('wide',a.labels['power'])]
    return elf(code),listing

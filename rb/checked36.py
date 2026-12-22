"""Validate changed selectors relative to the previously checked ELF."""
import struct
import z3 as z
from . import branches as b, proof35
from .language import check
from .sbpf import elf

norm=proof35.norm


def prove(goal):
    solver=z.Solver()
    solver.set(timeout=120000)
    solver.add(z.Not(goal))
    check(solver.check()==z.unsat,'unproved finance identity')


def swap(program,base,new,op):
    # Prove monotonicity of the rounded fee and the reinvestment bound.
    # The prior ELF checked both at runtime. These lemmas permit eliminating
    # only these particular checks, on the guarded rate and g domains.
    f=z.Int('f')
    rate=z.If(f/2>2500000,2500000,f/2)+z.If(f>10000000,(f-10000000)/10,0)
    prove(z.Implies(z.And(f>=500000,f<=890000000),z.And(rate>=0,rate<=f)))
    a,r,x,y,g=z.Ints('amount rate fee share g')
    B=10**9
    prove(z.Implies(z.And(a>=0,r>=0,r<=f,(y-1)*B<a*r,a*f<=x*B),y<=x))
    prove(z.Implies(z.And(x>=0,g>=0,g<=10000,y*10000<=x*g),y<=x))
    proof35.ratio_lemma(B,890000000,B-1)
    proof35.ratio_lemma(10000,10000,0)
    def collect(binary,ratio):
        code,mem,env,_,fields=b._fixed_abi(program,binary,op)
        rows={}
        for state,guard in b.execute(code,mem,fields,{ratio:'ratio','preserves_base':True}):
            guard=norm(guard)
            if z.is_false(guard):continue
            values=tuple(norm(state[k]) for k in fields)
            check(values not in rows,'ambiguous rate path')
            rows[values]=guard
        return rows,env
    old,e=collect(base,859)
    current,_=collect(new,841)
    check(old.keys()==current.keys() and len(old)==4,'fee outputs differ')
    amount=e['e']
    if op==4:
        amount=b.summary('muldiv',[e['b']+e['d'],amount,e['a']+e['c']+amount])[0]
    def split(x,y,d,bias):
        return z.UDiv(x,d)*y+z.UDiv(z.URem(x,d)*y+bias,d)
    fee=split(amount,e['f'],B,B-1)
    for values,guard in current.items():
        share=values[-1]
        rest=fee-share
        reinvest=split(rest,e['g'],10000,0)
        allowed={norm(z.ULE(share,fee)),norm(z.ULE(reinvest,rest))}
        if op==4:allowed.add(norm(z.ULE(amount,e['b'])))
        # Match every other condition and certify the guarded inputs.
        check_swap_guards(old[values], guard, allowed)


def check_swap_guards(original, candidate, allowed):
    """Prove both directions, even if simplification split or joined terms."""
    def terms(expr):
        if not z.is_and(expr):
            return {expr}
        return set().union(*(terms(child) for child in expr.children()))

    before, after = terms(original), terms(candidate)
    if after <= before and before - after <= allowed:
        return
    # No new restriction is permitted, even outside the certified bounds.
    # Only the reverse implication may use the independently proved bounds.
    def implies(source, target, reason):
        if target <= source:
            return
        goal = z.And(z.And(*source), z.Not(z.And(*(target - source))))
        check(proof35.discharge(goal) == z.unsat, reason)

    implies(before, after, 'new swap guard')
    implies(after | allowed, before, 'unexpected swap guard')


def liquidity(program,base,new):
    # If m=floor(deposit*e/r) and r<=e then m*r>(deposit-1)*e.
    # Together with m*r<=deposit*e this fixes the ceiling exactly.
    r,e,m,x=z.Ints('r e m deposit')
    prove(z.Implies(z.And(e>0,r>0,r<=e,m*r<=x*e,x*e<(m+1)*r),
                    z.And((x-1)*e<m*r,m*r<=x*e)))
    word=z.BitVecSort(64)
    floor=z.Function('floor_price',word,word,word,word)
    exact=z.Function('fits',word,word,word,z.BoolSort())
    ceil=z.Function('ceil_price',word,word,word,word)
    fits=z.Function('ceil_fits',word,word,word,z.BoolSort())
    def abstract(name,args):
        check(name in ('muldiv','muldiv_up'),'unknown helper')
        if name=='muldiv':return floor(*args),exact(*args)
        return ceil(*args),fits(*args)
    def paths(binary,ratio):
        code,mem,env,_,fields=b._fixed_abi(program,binary,5)
        rows=[]
        for state,guard in b.execute(code,mem,fields,{ratio:'ratio','preserves_base':True},
                                     ratio_summary=abstract):
            if not z.is_false(z.simplify(guard)):
                rows.append((guard,tuple(state[k] for k in fields)))
        return rows,env
    old,v=paths(base,859)
    current,_=paths(new,841)
    supply=v['e']
    assumptions=[z.Implies(supply!=0,z.And(ceil(mint,b.word(0),supply)==0,
                  fits(mint,b.word(0),supply))) for mint in
                  (floor(v['a'],supply,v['c']),floor(v['b'],supply,v['d']),b.word(-1))]
    for deposit,reserve in ((v['a'],v['c']),(v['b'],v['d'])):
        q=floor(deposit,supply,reserve)
        assumptions.append(z.Implies(z.And(reserve!=0,z.ULE(reserve,supply),exact(deposit,supply,reserve)),
                            z.And(ceil(q,reserve,supply)==deposit,fits(q,reserve,supply))))
    for left,right in ((old,current),(current,old)):
        for guard,outputs in left:
            matches=z.Or(*[z.And(g,*[x==y for x,y in zip(outputs,values)]) for g,values in right])
            prove(z.Implies(z.And(guard,*assumptions),matches))


def validate(program,base,new):
    from .final36 import BASE
    from hashlib import sha256
    from .sbpf import JUMPS
    check(sha256(base).hexdigest()==BASE,'unrecognized baseline')
    check(elf(new[120:])==new and len(new)==7760,'incorrect ELF envelope')
    old=list(struct.iter_unpack('<BBhi',base[120:]))
    code=list(struct.iter_unpack('<BBhi',new[120:]))
    relocation={}
    for start,end,index in ((0,27,0),(325,346,29),(27,31,50),(32,33,54),
                            (31,32,55),(33,174,56),(216,324,249),
                            (346,442,357),(443,458,453),(466,482,476),
                            (600,len(old),582)):
        relocation.update({i:index+i-start for i in range(start,end)})
    dest={**relocation,174:197,324:357,442:453}
    for i,j in relocation.items():
        op,ds,off,k=old[i]
        if op==5 or op&~8 in JUMPS.values():off=dest[i+1+off]-j-1
        if op==133:k=dest[i+1+k]-j-1
        check(code[j]==(op,ds,off,k),f'unexpected instruction {j}')
    check(code[27]==(85,4,22,10) and code[28]==old[27],'vault fast path')
    # The selector tests moved across one another, so compare both routes
    # for the entire u64 domain rather than only the fourteen public IDs.
    selector=z.Int('operation')
    entries=[788,453,57,478,478,192,582,606,254,697,28,357,720,395,766]
    def route(pc,depth=0):
        if pc in entries:return pc
        check(depth<12 and 0<=pc<len(code),'invalid dispatch')
        op,ds,off,k=code[pc]
        if pc in (50,51):return route(pc+1,depth+1)
        if op==5:return route(pc+1+off,depth+1)
        check(ds==4 and op in (21,37,85,181),'unexpected selector test')
        cond={21:selector==k,37:selector>k,85:selector!=k,181:selector<=k}[op]
        return z.If(cond,route(pc+1+off,depth+1),route(pc+1,depth+1))
    expected=788
    for i,pc in enumerate(entries):expected=z.If(selector==i,pc,expected)
    prove(z.Implies(z.And(selector>=0,selector<2**64),route(27)==expected))
    targets={841:'ratio',790:'power','preserves_base':True}
    for op in (1,10):
        check(proof35.validate(program,new,op,targets)['status']=='proved','IR mismatch')
    for op in (3,4):swap(program,base,new,op)
    liquidity(program,base,new)

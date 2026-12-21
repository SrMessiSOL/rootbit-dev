"""Cost-directed dispatch and terminal peepholes for fixed-layout programs."""
from .sbpf import Assembler, JUMPS, LOAD, STORE
from .language import check
from functools import lru_cache

ERR='error_1'


def slots(c, start, stop):
    """Normalize internal targets to relative indexes for structural matching."""
    for op,d,s,off,k,_ in c.insns[start:stop]:
        # Failure exits are linked later. Keep their exact identities in patterns.
        if isinstance(off,str) and off!=ERR and off not in c.failures.values():
            off=c.labels[off]-start
        yield op,d,s,off,k


def splice(c, i, n, out):
    end=i+n
    if any(isinstance(row[3],str) and i<c.labels.get(row[3],-1)<end
           for j,row in enumerate(c.insns) if not i<=j<end):
        return False
    def adjust(j):
        return j if j<=i else i if j<end else j+len(out.insns)-n
    c.labels={k:adjust(v) for k,v in c.labels.items()}
    c.labels.update({k:i+v for k,v in out.labels.items()})
    c.sections=[(k,adjust(v)) for k,v in c.sections]
    c.insns[i:end]=out.insns
    c.unique=out.unique
    return True


def pattern(c,i,old,new):
    n=len(old.insns)
    if list(slots(c,i,i+n))!=list(slots(old,0,n)):
        return False
    return splice(c,i,n,new)


def clamp(c,i):
    # Stack select followed immediately by its last read. Keep both the
    # selected value and the stored copy until the liveness sweep.
    if i+4>=len(c.insns):
        return
    _,_,src,off,_,_=c.insns[i]
    if src in (2,10) or not isinstance(off,int) or off>=0:
        return
    op,_,_,_,k,_=c.insns[i+1]
    if op not in (0xb5,0xbd):
        return
    old,new=Assembler(),Assembler()
    new.unique=c.unique
    for a in (old,new):
        done=a.label()
        if a is old:a.store(10,off,src)
        else:a.mov(2,src)
        rhs=c.insns[i+1][2] if op==0xbd else k
        if op==0xbd and rhs==2:return
        a.branch('<=',src,rhs,done,reg=op==0xbd)
        if op==0xbd:
            if a is old:a.store(10,off,rhs)
            else:a.mov(2,rhs)
        else:
            a.const(2,k)
            if a is old:a.store(10,off,2)
        a.mark(done)
        if a is old:a.load(2,10,off)
        else:a.store(10,off,2)
    pattern(c,i,old,new)


def wrapping(c,i):
    # if x > MAX-y then x-(MAX-y)-1 else x+y. The machine already wraps.
    if i+25>len(c.insns):return
    src,tmp,dst=(c.insns[i+n][3] for n in (0,1,19))
    if not all(type(x)==int for x in (src,tmp,dst)) or tmp==dst:return
    old,new=Assembler(),Assembler()
    more,done=old.label(),old.label()
    old.load(2,1,src)
    old.store(10,tmp,2)
    old.const(2,2**64-1)
    old.alu('-',2,0,reg=True)
    old.load(3,10,tmp)
    old.branch('<=',3,2,more,reg=True)
    old.mov(2,3)
    old.store(10,tmp,2)
    old.const(2,2**64-1)
    old.alu('-',2,0,reg=True)
    old.mov(3,2)
    old.load(2,10,tmp)
    old.branch('<',2,3,ERR,reg=True)
    old.alu('-',2,3,reg=True)
    old.const(3,1)
    old.branch('<',2,3,ERR,reg=True)
    old.alu('-',2,3,reg=True)
    old.store(10,dst,2)
    old.jump(done)
    old.mark(more)
    old.load(2,1,src)
    old.alu('+',2,0,reg=True)
    old.branch('<',2,0,ERR,reg=True)
    old.store(10,dst,2)
    old.mark(done)
    if not dead(c,i+len(old.insns),{3,tmp}):return
    new.unique=c.unique
    new.load(2,1,src)
    new.alu('+',2,0,reg=True)
    new.store(10,dst,2)
    pattern(c,i,old,new)


def saturated_sum(c,i):
    if i+16>len(c.insns):return
    src,tmp,dst=(c.insns[i+n][3] for n in (0,1,9))
    if not all(type(x)==int for x in (src,tmp,dst)) or tmp==src:return
    old,new=Assembler(),Assembler()
    new.unique=c.unique
    more,done=old.label(),old.label()
    old.load(2,10,src)
    old.store(10,tmp,2)
    old.const(2,2**64-1)
    old.alu('-',2,0,reg=True)
    old.load(3,10,tmp)
    old.branch('<=',3,2,more,reg=True)
    old.const(2,2**64-1)
    old.store(1,dst,2)
    old.jump(done)
    old.mark(more)
    old.load(2,10,src)
    old.alu('+',2,0,reg=True)
    old.branch('<',2,0,ERR,reg=True)
    old.store(1,dst,2)
    old.mark(done)
    if not dead(c,i+len(old.insns),{3,tmp}):return
    done=new.label()
    new.load(2,10,src)
    new.alu('+',2,0,reg=True)
    new.branch('>=',2,0,done,reg=True)
    new.const(2,-1)
    new.mark(done)
    new.store(1,dst,2)
    pattern(c,i,old,new)


def dead(c,i,values,depth=0):
    if depth>9:return False
    for op,d,s,o,k,_ in c.insns[i:]:
        if not values:return True
        if op==0x95:return 0 not in values
        if op==0x85 or op==5:return False
        if op in STORE.values():
            if d in values or s in values:return False
            if d==10 and op==0x7b:values.discard(o)
        elif op in LOAD.values():
            if s in values or (s==10 and o in values):return False
            values.discard(d)
        elif op&~8 in JUMPS.values():
            if d in values or (op&8 and s in values):return False
            if o!=ERR and o not in c.failures.values():
                if not dead(c,c.labels[o],values.copy(),depth+1):return False
        elif op:
            if op&8 and s in values:return False
            if op in (0xb7,0xbf,0x18):values.discard(d)
            elif d in values:return False
    return True


def floor_cap(c,i):
    # Compute min(cap, (now-start)/period) once on the guarded path.
    if i+16>=len(c.insns):return
    off=c.insns[i+1][3]
    if type(off)!=int or off>=0 or i+16>=len(c.insns):return
    old,new=Assembler(),Assembler()
    new.unique=c.unique
    for a in (old,new):
        done=a.label()
        # Retain the outer branch, which proves now >= start.
        if a is old:
            a.store(10,off,7)
            a.branch('<=',0,0,done)
            for j in range(2):
                a.mov(2,5)
                a.branch('<',5,9,ERR,reg=True)
                a.alu('-',2,9,reg=True)
                a.branch('==',0,0,ERR)
                a.alu('/',2,0,reg=True)
                if not j:a.branch('>=',2,7,done,reg=True)
            a.store(10,off,2)
            a.mark(done)
        else:
            a.mov(2,7)
            a.branch('==',0,0,done)
            a.mov(2,5)
            a.alu('-',2,9,reg=True)
            a.alu('/',2,0,reg=True)
            a.branch('<=',2,7,done,reg=True)
            a.mov(2,7)
            a.mark(done)
            a.store(10,off,2)
    if (c.insns[i][:3]==(0xad,5,9) and i+1 not in c.labels.values()
            and c.labels.get(c.insns[i][3],-1)>=i+1+len(old.insns)
            and c.insns[i+1+len(old.insns)][:2]==(0x7b,10)
            and c.insns[i+2+len(old.insns)][:4]==(0x79,2,10,off)):
        pattern(c,i+1,old,new)


def optimize(c):
    for i in range(len(c.insns)-1,-1,-1):
        op,d,s=c.insns[i][:3]
        if op==0x79 and d==2:
            if s==1:wrapping(c,i)
            if s==10:saturated_sum(c,i)
        elif op==0x7b and d==10:clamp(c,i)
        elif op==0xad:floor_cap(c,i)
    for i in reversed(range(len(c.insns))):
        if c.insns[i][0] in (0x7b,0xbf):terminal(c,i)
    fold_moves(c)
    for i in reversed(range(len(c.insns))):
        op=c.insns[i][0]
        if op==0x0f:limit_sum(c,i)
        elif op==0x79:bounded_pages(c,i)
        elif op==0xb7:factor(c,i)
    dispatch(c)


def dispatch(c):
    """Recover a dense forward switch and rebuild it using weighted comparisons."""
    code=c.insns
    # Accept only a constant-zero initialization followed by a branch chain
    # whose bodies are closed, with one selector register and a bounded domain.
    for start,row in enumerate(code):
        if row[:5]!=(0xb7,2,0,0,0):continue
        head=start+1
        while head<len(code) and code[head][:3]==(0x7b,1,2):head+=1
        if head-start<4 or head>=len(code) or code[head][0]!=0x55:continue
        if switch(c,start,head):break


def switch(c,start,head):
    code=c.insns
    reg=code[head][1]
    if reg in (1,2,10):return False
    fields={row[3] for row in code[start+1:head]}
    if any(type(x)!=int or x<96 or x%8 for x in fields):return False
    tests=set()
    bodies={}
    def trace(x):
        j=head
        while j<len(code):
            op,d,s,label,k,_=code[j]
            if d!=reg or op not in (0x25,0x55) or k<0 or k>63:break
            if j>head and code[j-1][0]!=0x95 and j-1 not in tests:break
            tests.add(j)
            if (x>k if op==0x25 else x!=k):
                if label==ERR:return -1
                # The rebuilt switch has only one default error destination.
                # Decline this rewrite instead of collapsing a custom status.
                if label in c.failures.values():return -2
                target=c.labels[label]
                if target<=j:return -2
                j=target
            else:j+=1
        return j
    routes=[trace(x) for x in range(65)]
    if routes[-1]!=-1 or -2 in routes or not 6<=len(tests)<=32:return False
    high=max((x for x in range(64) if routes[x]>=0),default=0)
    if not high or any(v<0 for v in routes[:high+1]):return False
    entries=sorted(set(routes[:high+1]))
    if entries[-1]>=len(code):return False
    for i in tests:
        if i!=head and code[i-1][0]!=0x95 and i-1 not in tests:return False
    for j in entries:
        end=min([t for t in [*tests,*entries] if t>j]+[len(code)])
        if j in tests or end<=j or (end!=len(code) and code[end-1][0]!=0x95):return False
        bodies[j]=end
    if len(tests)+sum(b-j for j,b in bodies.items())!=len(code)-head:return False
    if any(isinstance(r[3],str) and c.labels.get(r[3],0)>start for r in code[:start]):return False
    needs={}
    for j,end in bodies.items():
        required={end:set(fields)}
        for i in reversed(range(j,end)):
            op,d,s,o,k,_=code[i]
            need=required[i+1].copy()
            if op==0x95:need=set(fields)
            if isinstance(o,str) and o!=ERR:
                t=c.labels.get(o,-1)
                if t<=i or (t>=end and t!=len(code)):return False
                if op==5:need=required.get(t,fields).copy()
                else:need.update(required.get(t,fields))
            if op==0x7b and d==1:need.discard(o)
            if op in LOAD.values() and s==1:
                if any(abs(o-x)<8 for x in fields):return False
            if op==0x85 and row_call_invalid(code[i]):return False
            required[i]=need
        needs[j]=required[j]
    a=Assembler()
    a.unique=c.unique
    names={j:a.label() for j in entries}
    # Prefer low-cost paths on uniform selectors. The final interval falls
    # through to the first physical arm when possible.
    groups=[]
    for x,j in enumerate(routes[:high+1]):
        if groups and groups[-1][2]==j:groups[-1]=(groups[-1][0],x,j)
        else:groups.append((x,x,j))
    if len(groups)>24:return False
    weights=[(hi-lo+1)*(1+48/(bodies[j]-j)) for lo,hi,j in groups]
    if getattr(c,'compact_wide',False):
        # Give short arms a higher relative weight, limiting outliers.
        weights=[(hi-lo+1)*(1+128/max(16,bodies[j]-j)) for lo,hi,j in groups]
    lower=None
    global_alloc=getattr(c,'global_alloc',False)
    if global_alloc:
        # A preceding lower bound dominates the entire tree when no edge
        # enters the status store or the zero initialization directly.
        if (start>=2 and code[start-2][:5]==(0xa5,reg,0,ERR,1)
                and code[start-1][:3]==(0x7b,1,2)
                and not any(start-2<v<=start for v in c.labels.values())
                and groups[0][1]==0):
            del groups[0],weights[0]
            if getattr(c,'tuned',False):
                lower=groups[0][2]
            # A previously peeled selector can never reach this switch.
            # Require a single incoming edge and no physical fallthrough.
            if getattr(c,'tuned',False) and start>=3 and code[start-3][0]==149:
                inbound=[r for r in code[:start-2] if isinstance(r[3],str)
                         and c.labels.get(r[3])==start-2]
                if len(inbound)==1 and inbound[0][:3]==(0x55,reg,0):
                    for idx,(lo,hi,_) in enumerate(groups):
                        if lo==hi==inbound[0][4] and 0<idx<len(groups)-1:
                            del groups[idx],weights[idx]
                            break
        # Only the far right subtree needs to distinguish out-of-range inputs.
        groups.append((high+1,high+1,-1))
        names[-1]=ERR
        weights.append(0.01)
    @lru_cache(None)
    def plan(lo,hi):
        if hi-lo<=1:return 0,None
        choices=[]
        for m in range(lo+1,hi):
            price=plan(lo,m)[0]+plan(m,hi)[0]
            choices.append((price,m))
        price,m=min(choices)
        return price+sum(weights[lo:hi]),m
    tuned=getattr(c,'tuned',False)
    reloc={}
    peeled_min=False
    def body(j):
        a.mark(names[j])
        if j==lower and not peeled_min:a.branch('<',reg,1,ERR)
        for off in sorted(needs[j]):a.store(1,off,2)
        for i in range(j,bodies[j]):
            reloc[i]=len(a.insns)
            a.insns.append(code[i])
    def tree(lo,hi):
        nonlocal peeled_min
        if hi-lo==1:
            j=groups[lo][2]
            if tuned and j!=-1 and sum(g[2]==j for g in groups)==1 and code[bodies[j]-1][0]==149:
                body(j)
            else:a.jump(names[j])
            return
        m=plan(lo,hi)[1]
        limit=groups[m-1][1]
        if m==lo+1:
            if (getattr(c,'fused',False) and lo==0 and limit==1 and lower==groups[0][2]
                    and sum(row[2]==lower for row in groups)==1):
                peeled_min=True
                a.branch('==',reg,1,names[lower])
                a.branch('==',reg,0,ERR)
            else:a.branch('<=',reg,limit,names[groups[lo][2]])
            tree(m,hi)
        elif m==hi-1:
            a.branch('>',reg,limit,names[groups[m][2]])
            tree(lo,m)
        else:
            right=a.label()
            a.branch('>',reg,limit,right)
            tree(lo,m)
            a.mark(right)
            tree(m,hi)
    a.const(2,0)
    if not global_alloc:a.branch('>',reg,high,ERR)
    tree(0,len(groups))
    for j in bodies:
        if j not in reloc:body(j)
    reloc[len(code)]=len(a.insns)
    for key,t in c.labels.items():
        if t in reloc:a.labels[key]=reloc[t]
    old_sections=c.sections
    c.labels={k:v for k,v in c.labels.items() if v<=start}
    c.labels.update({k:start+v for k,v in a.labels.items()})
    c.insns=code[:start]+a.insns
    c.unique=a.unique
    c.sections=sorted([(k,v if v<=start else start+reloc[v]) for k,v in old_sections
                       if v<=start or v in reloc],key=lambda x:x[1])
    if lower is not None:
        empty=Assembler()
        empty.unique=c.unique
        splice(c,start-2,1,empty)
    return True


def row_call_invalid(row):
    return row[2]!=1 or row[5] not in ('local ratio','local power')


def terminal(c,i):
    """Fuse common stack-based selects when the loaded values die at exit."""
    r=c.insns[i:]
    if len(r)<6:return
    def fits(start, ins):
        return len(r)>=start+len(ins) and list(slots(c,i+start,i+start+len(ins)))==ins
    a=Assembler()
    a.unique=c.unique
    # max(x,y) immediately consumed by a scalar expression
    if r[0][:3]==(0x7b,10,9) and r[1][:3]==(0xbd,0,9):
        off=r[0][3]
        if fits(0,[(0x7b,10,9,off,0),(0xbd,0,9,3,0),(0x7b,10,0,off,0),(0x79,2,10,off,0)]):
            if not dead(c,i+4,{off}):return
            join=a.label()
            a.mov(2,9)
            a.branch('<=',0,9,join,reg=True)
            a.mov(2,0)
            a.mark(join)
            splice(c,i,4,a)
    # Output a computed value, its nonnegative remainder, and a Boolean flag.
    if len(r)>=16 and r[0][:3]==(0xbf,0,2):
        x,y,z,tmp=[r[k][3] for k in (1,10,13,3)]
        if not all(type(v)==int for v in (x,y,z,tmp)):return
        if fits(0,[(191,0,2,0,0),(123,1,0,x,0),(183,2,0,0,0),(123,10,2,tmp,0),
                   (61,6,0,9,0),(191,2,0,0,0),(173,0,6,ERR,0),(31,2,6,0,0),
                   (123,10,2,tmp,0),(121,2,10,tmp,0),(123,1,2,y,0),
                   (45,7,2,14,0),(183,2,0,0,1),(123,1,2,z,0),(183,0,0,0,0),(149,0,0,0,0)]):
            remain,flag=a.label(),a.label()
            a.store(1,x,2)
            a.const(0,0)
            a.branch('>=',6,2,remain,reg=True)
            a.mov(0,2)
            a.alu('-',0,6,reg=True)
            a.mark(remain)
            a.store(1,y,0)
            a.branch('>',7,0,flag,reg=True)
            a.const(2,1)
            a.store(1,z,2)
            a.mark(flag)
            a.finish(0)
            splice(c,i,16,a)
    # Checked multiply-add ending in a store.
    if len(r)>=16 and r[0][:3]==(0x7b,10,2) and r[1][:3]==(0x7b,10,8):
        x,y,z=r[0][3],r[1][3],r[13][3]
        if x==y or not all(type(v)==int for v in (x,y,z)):return
        if fits(0,[(123,10,2,x,0),(123,10,8,y,0),(121,2,10,x,0),(191,3,6,0,0),
                   (21,6,0,8,0),(183,4,0,0,-1),(63,4,6,0,0),(45,2,4,ERR,0),
                   (47,2,3,0,0),(191,3,2,0,0),(121,2,10,y,0),(15,2,3,0,0),
                   (173,2,3,ERR,0),(123,1,2,z,0),(183,0,0,0,0),(149,0,0,0,0)]):
            zero=a.label()
            a.branch('==',6,0,zero)
            a.const(4,-1)
            a.alu('/',4,6,reg=True)
            a.branch('>',2,4,ERR,reg=True)
            a.mark(zero)
            a.alu('*',2,6,reg=True)
            a.alu('+',2,8,reg=True)
            a.branch('<',2,8,ERR,reg=True)
            a.store(1,z,2)
            splice(c,i,14,a)


def fold_moves(c):
    # Scalar update through a dead temporary.
    for i in reversed(range(len(c.insns)-2)):
        first,op,last=c.insns[i:i+3]
        if first[:2]!=(0xbf,2) or op[:2]!=(0x0f,2):continue
        x=first[2]
        if x in (1,2,10) or op[2]==2 or last[:3]!=(0xbf,x,2):continue
        if dead(c,i+3,{2}):
            a=Assembler()
            a.unique=c.unique
            a.alu('+',x,op[2],reg=True)
            splice(c,i,3,a)


def limit_sum(c,i):
    # Recover an unsigned min after a wrapping addition, including the
    # redundant copied bound check introduced by a narrowed local.
    r=c.insns[i:i+16]
    if len(r)!=16 or r[0][:3]!=(0x0f,2,0) or r[4][0]!=0x18:return
    limit=r[4][4]+(r[5][4]<<32)
    x,y,z=(r[n][3] for n in (1,3,10))
    if not all(type(v)==int for v in (x,y,z)) or x==y or not dead(c,i+16,{2,3,x,y}):return
    a,b=Assembler(),Assembler()
    b.unique=c.unique
    skip=a.label()
    a.alu('+',2,0,reg=True)
    a.store(10,x,2)
    a.load(2,10,x)
    a.store(10,y,2)
    a.const(2,limit)
    a.load(3,10,y)
    a.branch('<=',3,2,skip,reg=True)
    a.store(10,x,2)
    a.mark(skip)
    a.store(1,z,7)
    a.load(2,10,x)
    a.mov(9,2)
    a.const(2,limit)
    a.branch('>',9,2,ERR,reg=True)
    keep=b.label()
    b.alu('+',2,0,reg=True)
    b.const(9,limit)
    b.branch('>=',2,9,keep,reg=True)
    b.mov(9,2)
    b.mark(keep)
    b.store(1,z,7)
    pattern(c,i,a,b)


def bounded_pages(c,i):
    r=c.insns[i:i+19]
    if len(r)<19 or r[0][:3]!=(0x79,2,1) or r[2][:3]!=(0x7b,10,5):return
    ptr,slot,pages=(r[j][3] for j in (0,2,7))
    top,cap,increment,den,maximum=(r[j][4] for j in (1,3,10,11,18))
    if not all(type(x)==int for x in (ptr,slot,pages)) or slot==pages:return
    if min(top,cap,increment)<0 or den<=0 or maximum<max(1,(top+increment)//den):return
    if not dead(c,i+19,{slot,pages,2}):return
    a,b=Assembler(),Assembler()
    b.unique=c.unique
    selected,end=a.label(),a.label()
    a.load(2,1,ptr)
    a.branch('>',2,top,ERR)
    a.store(10,slot,5)
    a.branch('<=',5,cap,selected)
    a.const(2,cap)
    a.store(10,slot,2)
    a.mark(selected)
    a.const(2,1)
    a.store(10,pages,2)
    a.load(2,1,ptr)
    a.branch('<=',2,0,end)
    a.alu('+',2,increment)
    a.alu('/',2,den)
    a.store(10,pages,2)
    a.mark(end)
    for off,dst,k in ((slot,5,cap),(pages,4,maximum)):
        a.load(2,10,off)
        a.mov(dst,2)
        a.branch('>',dst,k,ERR)
    selected,end=b.label(),b.label()
    b.load(2,1,ptr)
    b.branch('>',2,top,ERR)
    b.branch('<=',5,cap,selected)
    b.const(5,cap)
    b.mark(selected)
    b.const(4,1)
    b.branch('==',2,0,end)
    b.alu('+',2,increment)
    b.alu('/',2,den)
    b.mov(4,2)
    b.mark(end)
    pattern(c,i,a,b)


def factor(c,i):
    # Two affine values share a product. The original unguarded ALUs
    # operate modulo 2^64, so reassociation preserves all word results.
    r=c.insns[i:i+12]
    if len(r)<12 or r[0][:2]!=(0xb7,2) or r[5][:2]!=(0xb7,2):return
    left,right=r[10][3],r[11][3]
    if not all(type(v)==int for v in (left,right)) or not dead(c,i+12,{2,5}):return
    a,b=Assembler(),Assembler()
    b.unique=c.unique
    b.alu('*',5,7,reg=True)
    for base,reg,dst in ((r[0][4],0,4),(r[5][4],6,7)):
        a.const(2,base)
        a.alu('+',2,reg,reg=True)
        a.alu('*',2,7,reg=True)
        a.alu('*',2,5,reg=True)
        a.mov(dst,2)
        b.const(dst,base)
        b.alu('+',dst,reg,reg=True)
        b.alu('*',dst,5,reg=True)
    for program in (a,b):
        program.store(1,left,4)
        program.store(1,right,7)
    pattern(c,i,a,b)

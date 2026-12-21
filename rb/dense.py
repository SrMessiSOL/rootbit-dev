"""Late, forward-only reductions for the fixed finance ABI."""
from .adaptive import splice
from .sbpf import Assembler


def optimize(c):
    if c.repeat_bounds or not c.fixed:
        return
    # Keep opaque paired routines intact. Their internal PCs are proof cuts.
    start = max((i+127 for i,row in enumerate(c.insns)
                 if row[0]==119 and row[4]==42), default=0)
    # A temporary used only for stores before a fresh definition is dead.
    for i in reversed(range(start,len(c.insns))):
        op,d,s,*_ = c.insns[i]
        if op!=191 or d in (1,10) or s in (1,10):
            continue
        a=Assembler()
        a.unique=c.unique
        for j in range(i+1,len(c.insns)):
            k,x,y,off,_,_=c.insns[j]
            if k==123 and x==1:
                a.store(x,off,s if y==d else y)
                continue
            if j>i+1 and ((k in (183,191,121) and x==d and y!=d) or
                           (k==149 and d in (2,3,4,5))):
                # No alternate entry into rewritten stores, including calls.
                if not any(i<t<j for t in c.labels.values()):
                    splice(c,i,j-i,a)
            break
    # Share equal success tails with one forward jump. Keep any interior
    # label in place and never rewrite a local subroutine entry.
    if not getattr(c,"dense",False):return
    targets={}
    for i in reversed(range(start,len(c.insns)-1)):
        if c.insns[i][:5]!=(183,0,0,0,0) or c.insns[i+1][0]!=149:
            continue
        if i+1 in c.labels.values():
            continue
        key=tuple(row[:5] for row in c.insns[i:i+2])
        if key not in targets:
            name=c.label()
            c.labels[name]=i
            targets[key]=name
        else:
            a=Assembler()
            a.unique=c.unique
            a.jump(targets[key])
            splice(c,i,2,a)

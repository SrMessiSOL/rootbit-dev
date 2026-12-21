"""Check linked selector 2/6 paths against paired37 arithmetic cut points."""
import hashlib,sys
from pathlib import Path
import z3 as z
from rb import branches as br,ir
from rb.language import Program,check

def prove(binary):
    from compare.paired37 import prove as arithmetic
    from compare.cuts37 import prove as guards
    check(arithmetic()==14,'incomplete arithmetic checks')
    guards()
    source=Path('compare/full.root').read_bytes()
    check(hashlib.sha256(source).hexdigest()=='c9bbbb12ca37bd2398545a74ed3cfb06addf8866fa3c0aa3512a56e8958a4093',
          'different source specification')
    program=Program(ir.encode(source.decode()))
    # Freeze the helper whose unsigned floor contract is used below.
    # Check it independently of dispatch so the contract cannot be applied
    # to arbitrary calls, even if a branch or a call target changes.
    code,_,_,_,_=br._fixed_abi(program,binary,2)
    offset=next((i for i in range(len(code)) if code[i:i+2]==[(24,9,0,0),(0,0,0,1)]),None)
    check(offset is not None,'missing ratio helper')
    check(hashlib.sha256(binary[120+offset*8:]).hexdigest()=='adf81b769a2f7ed4356e4816e2418ac034f454e39788aedef2526729760ff80c','unrecognized ratio suffix')
    def norm(x):return br.canonical_words(z.simplify(x))
    W=br.word
    U=z.UDiv
    M=z.URem
    floor=z.Function('checked_floor',*[z.BitVecSort(64)]*4)
    def ratio(name,args):
        check(name=='muldiv','expected floor')
        return floor(*args),z.BoolVal(True)
    for selector in (2,6):
        code,mem,env,_,fields=br._fixed_abi(program,binary,selector)
        a,b,c,d,e,f=[env[k] for k in 'abcdef']
        den,x,y=(b,d,b-c) if selector==2 else (d,b,c)
        domain=z.And(z.UGT(den,0),z.ULE(a,den),z.ULE(c,b) if selector==2 else z.UGT(a,0))
        # Corresponding ideal quotients. Abstracting them independently
        # proves the comparison for all legal values of the two floors.
        p,q=z.BitVecs('ideal_p ideal_q',64)
        idealQ=z.If(y==0,W(0),q) if selector==2 else q
        def short(v,split):
            hi=z.LShR(a,21)
            lo=a & (2**21-1)
            r=M(v,den) if split else v
            t=hi*r
            part=(U(t,den)<<21)+U(r*lo+(M(t,den)<<21),den)
            return part+U(v,den)*a if split else part
        k=U(W(-1),den)
        regions=[(z.ULT(den,2**42),short(x,True),short(y,selector==6))]
        if selector==6:
            regions.append((z.And(z.UGE(den,2**42),z.ULT(den,2**48)),floor(a,x,den),floor(a,y,den)))
        regions.append((z.UGE(den,2**(42 if selector==2 else 48)),floor(a*k,x,den*k),floor(a*k,y,den*k)))
        paths=list(br.execute(code,mem,fields,{offset:'ratio','preserves_base':True},ratio_summary=ratio))
        for j,(region,first,second) in enumerate(regions):
            accepted=[]
            def cut(t):
                return z.simplify(z.substitute(norm(t),(norm(first),p),(norm(second),idealQ)))
            for state,guard in paths:
                g=cut(guard)
                solver=z.Solver()
                solver.set(timeout=30000)
                solver.add(region,g)
                if solver.check()==z.unsat:continue
                values=[cut(state[(1,i,8)]) for i in range(96,144,8)]
                solver.add(z.Or(*[v!=w for v,w in zip(values,[1,p,idealQ,0,0,0])]))
                check(solver.check()==z.unsat,f'outputs {selector}/{j}')
                accepted.append(g)
            solver=z.Solver()
            solver.set(timeout=30000)
            expected=domain if selector==2 else z.And(domain,z.UGE(p,e),z.UGE(q,f))
            solver.add(region,z.Or(*accepted)!=expected)
            check(solver.check()==z.unsat,f'guards {selector}/{j}')
            print('LINKED',selector,j,len(accepted),flush=True)

if __name__=='__main__':prove(Path(sys.argv[1]).read_bytes())

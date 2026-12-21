"""Arithmetic contracts at the finance instruction boundaries."""
import z3 as z

def prove():
    m=2**64-1
    x,r,e,s,q,a,b,d,p,f,g=z.Ints('amount reserve supply minted charge paid balance denom first min1 min2')
    def excludes(label,*terms):
        solver=z.Solver()
        solver.set(timeout=90000)
        solver.add(*terms)
        verdict=solver.check()
        if verdict!=z.unsat: raise ValueError((label,verdict,solver.reason_unknown()))
        print('UNSAT',label,flush=True)
    # A successful checked floor constrains all subsequent ceilings.
    # q is the unique integer with (q-1)e < sr <= qe.
    excludes('minimum bounds product',r>0,s>=0,s<=p,p*r<=x*e,s*r>x*e)
    excludes('ceiling fits',x>=0,x<=m,e>0,r>=0,s>=0,s*r<=x*e,
             (q-1)*e<s*r,s*r<=q*e,z.Or(q>x,q<0,q>m))
    excludes('zero reserve',r==0,e>0,x>=0,s*r>x*e)
    # With integer arithmetic a quotient fits iff numerator < (m+1)*d.
    for op in [2,6]:
        domain=[d>=1,d<=m,a>=int(op==6),a<=d,b>=0,b<=m,x>=0,x<=m]
        if op==2: domain += [b<=d]
        for label,y in [('p',x),('q',d-b if op==2 else b)]:
            excludes((op,label,'floor status'),*domain,
                     z.Or(a*y<0,a*y>=(m+1)*d))
    # Unsigned minimum checks can be done before or after computing q.
    rejects=z.Or(p<f,q<g)
    excludes('withdrawal guard',z.Not(z.And(p>=f,q>=g))!=rejects)
    excludes('claim complement zero',d>0,a>=0,a<=d,b==d,a*(d-b)/d!=0)
    # The short digit branch uses the same code for both operations.
    excludes('selector split',z.And(z.Or(a==2,a==6),
             z.Xor(a!=2,a==6)))
    excludes('wide partition',d>0,d<=m,z.Xor(d>=2**48,d/2**42>=64))
    excludes('short partition',d>0,d<=m,z.Xor(d<2**42,d/2**42==0))

if __name__=='__main__':prove()

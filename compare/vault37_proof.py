"""Integer proof for each independent checked aggregation in vault37_trial."""
import z3 as z


def prove():
    a,b,c,d=z.Ints('a b c d')
    limit=2**64
    solver=z.Solver()
    for v in (a,b,c,d):
        solver.add(v>=0,v<limit)
    staged=z.And(a>=b,a-b>=c,a-b-c>=d)
    first=(b+c)%limit
    total=(first+d)%limit
    grouped=z.And(first>=c,total>=d,a>=total)
    solver.add(z.Or(z.Xor(staged,grouped),z.And(staged,a-b-c-d!=a-total)))
    if solver.check()!=z.unsat:
        raise ValueError('could not establish equivalence')


if __name__=='__main__':
    prove()
    print('vault arithmetic equivalence passed')

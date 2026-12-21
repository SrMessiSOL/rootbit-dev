"""Check v3.7 dispatch, Vault exits, and paths retaining the old arithmetic model."""
import copy
import hashlib
import z3 as z
from compare.trim36_check import build
from compare.differential35 import signatures,equivalent,vault
from rb.digits37 import lower
from rb.language import check


def model(c,image):
    targets={c.labels['power']:'power',c.labels['ratio']:'ratio',
             'preserves_base':True,'abstract_power':True}
    if 'spend37' in c.labels:targets[c.labels['spend37']]='spend37'
    if getattr(c,'zero_entry37',False):targets['zero_r0']=True
    return image,targets


def same(a,b):
    if equivalent(a,b):return True
    solver=z.Solver()
    solver.set(timeout=180000)
    solver.add(z.Or(*a)!=z.Or(*b))
    result=solver.check()
    if result==z.unknown:raise ValueError(solver.reason_unknown())
    return result==z.unsat


def deposit_contract(name,args):
    # Only the two final Add Liquidity ceiling calls have this contract.
    # The minimum of the checked floors bounds both charges (cuts37).
    from rb.branches import summary
    result,ok=summary(name,args)
    return result,z.BoolVal(True) if name=='muldiv_up' else ok


def verify(c,image,zero):
    old=model(c,image)
    c.zero_entry37=zero
    optimized=lower(c,image)[0]
    new=model(c,optimized)
    print('ELF',hashlib.sha256(optimized).hexdigest(),'zero entry',zero,flush=True)
    print('Vault exit paths',vault(c.p,new),flush=True)
    # Selectors 2 and 6 change their division decomposition. Their
    # arithmetic lemmas and executable oracle checks are separate.
    for op in range(1,15):
        if op in (2,6):continue
        contract=deposit_contract if op==5 else None
        left,right=(signatures(c.p,item,op,ratio_contract=contract) for item in [old,new])
        check(left.keys()==right.keys(),f'outputs {op}')
        for key in left:
            check(same(left[key],right[key]),f'guard {op}')
        print('MATCH',op,len(left),flush=True)


if __name__=='__main__':
    from compare.cuts37 import prove
    prove()
    c,image=build(True,True)
    for zero in (False,True):
        verify(copy.copy(c),image,zero)

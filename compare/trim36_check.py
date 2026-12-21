"""Run with python -m compare.trim36_check from the repository root."""
import hashlib
import struct
from pathlib import Path

import z3 as z
from rb import ir, proof35, trim36
from rb.compiler import Compiler
from rb.language import Program, check
from compare.differential35 import equivalent, signatures


def build(trim, compact=False):
    c = Compiler(Program(ir.encode(Path('compare/full.root').read_text())))
    c.fused = c.compact_wide = c.precision = c.tuned = c.global_alloc = True
    c.adaptive = c.paired = c.live_alloc = c.compact_errors = c.range_opt = True
    c.inline_power = c.finance_opt = c.finance_next = True
    c.finance_trim = trim
    c.finance_compact = compact
    binary = c.build()[0]
    return c, binary


def paths(c, binary, op):
    targets = {c.labels[k]: k for k in ('power', 'ratio')}
    targets.update(preserves_base=True, abstract_power=True)
    if op == 2:
        from rb.pairproof import certify
        targets["pair"] = certify(list(struct.iter_unpack("<BBhi",binary[120:])))
    return signatures(c.p, (binary, targets), op)


def compare(old, new):
    before, base = old
    after, candidate = new
    check(hashlib.sha256(base).hexdigest()==trim36.BASE, 'wrong reference')
    trim36.prove()
    # The integer cap lemma establishes that the reset of r8 in this arm
    # is redundant. Normalize only those two slots in a proof-only copy.
    image = bytearray(base)
    lo = 120 + 666*8
    check(image[lo:lo+16] == struct.pack('<BBhIBBhI',24,8,0,0xcab6d7d1,0,0,0,19),
          'unexpected cap literal')
    image[lo:lo+16] = struct.pack('<BBhi',191,136,0,0)*2
    return compare_groups(before,base,after,candidate,(3,4,7,8,11,12),image)

def compare_groups(before,base,after,candidate,ops,image=None):
    groups = {}
    for op in ops:
        left = paths(before, bytes(image) if op==7 and image is not None else base, op)
        right = paths(after, candidate, op)
        check(left.keys()==right.keys(), f'output groups differ for {op}')
        for k, guards in left.items():
            other = right[k]
            if equivalent(guards, other):
                continue
            # Addition can use either input for overflow detection. Prove
            # the changed conjuncts without assuming common path constraints.
            check(len(guards)==len(other)==1 and z.is_and(guards[0]) and z.is_and(other[0]),
                  f'guard grouping differs for {op}')
            a, b = set(guards[0].children()), set(other[0].children())
            # A positive cap makes the zero test redundant on the capped arm.
            # A proof under a subset of shared hypotheses suffices for both paths.
            shared = set()
            if op == 12:
                shared = {t for t in a & b if "data.c" in t.sexpr() and len(t.sexpr()) < 200}
            def normalize(t):
                if z.is_not(t) and z.is_eq(t.arg(0)) and z.is_bv(t.arg(0).arg(0)):
                    x,y=t.arg(0).children()
                    return proof35.norm(x-y)!=0
                return t
            def side(items):
                return z.And(*(normalize(t) for t in items))
            check(proof35.discharge(z.And(*shared,side(a-b) != side(b-a)))==z.unsat,
                  f'inconclusive guard comparison for {op}')
        groups[op] = len(left)
    return groups


if __name__=='__main__':
    print(compare(build(False), build(True)))

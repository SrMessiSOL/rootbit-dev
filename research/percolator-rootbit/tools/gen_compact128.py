"""Specialized exact U128/I128 arithmetic; same radix as the U256 kernels.

U128 persistent-width arithmetic is separated from generic U256 helpers so
the compiler emits only half as many long-division rounds. Exact U256 product.
"""
from gen_limbs import B, ROOT, make, words, split, store, cmp, shift_words, word_or
from gen_signed import mutable_digits

K=4
S=B//2


def complement(prefix,carry,tmp):
    body=[f"{carry} = 1"]
    for i in range(K):
        body += [f"{tmp} = {B-1} - {prefix}{i} + {carry}",
                 f"{prefix}{i} = {tmp} % {B}",f"{carry} = {tmp} / {B}"]
    return body


def division_body():
    # n0..n7 (U256 product); d0,d1 immutable denominator; qo0..qo3 quotient.
    body=["require (d0 | d1) != 0 else 100","var relation = 1"]
    body+=mutable_digits("d","dd",2)
    body += [f"var rem{i} = n{i+K}" for i in range(K)]
    body+=cmp("rem","dd",K,"relation")+["require relation == 0 else 108"]
    for s in (2,1):
        body += [f"var sh{s} = 0",f"if {word_or('dd',range(K-s,K))} == 0" if s>1 else "if dd3 == 0",
                 f"require {word_or('n',range(2*K-s,2*K))} == 0 else 108" if s>1 else "require n7 == 0 else 108",
                 f"sh{s} = 1"]+shift_words("dd",K,s,True)+shift_words("n",2*K,s,True)+["end"]
    body += ["require dd3 != 0 else 106","var factor = 1","var leading = dd3"]
    for s in (16,8,4,2,1):
        body += [f"if leading < {B>>s}",f"leading = leading * {1<<s}",f"factor = factor * {1<<s}","end"]
    body += ["var t = 0","var carry = 0","var borrow = 0","var qhat = 0"]
    for p,n in (("dd",K),("n",2*K)):
        body += ["carry = 0"]
        for i in range(n):
            body += [f"t = {p}{i} * factor + carry",f"{p}{i} = t % {B}",f"carry = t / {B}"]
        body += ["require carry == 0 else 106"]
    body += [f"require dd3 >= {S} else 106"]+[f"rem{i} = n{i+K}" for i in range(K)]
    body += ["relation = 1"]+cmp("rem","dd",K,"relation")+["require relation == 0 else 106"]
    body += [f"var z{i} = 0" for i in range(K+1)]+[f"var p{i} = 0" for i in range(K+1)]
    body += [f"var qo{i} = 0" for i in range(K)]
    for j in reversed(range(K)):
        body += [f"z0 = n{j}"]+[f"z{i+1} = rem{i}" for i in range(K)]
        body += [f"qhat = (z4 * {B} + z3) / dd3",f"if qhat >= {B}",f"qhat = {B-1}","end","carry = 0"]
        for i in range(K):
            body += [f"t = qhat * dd{i} + carry",f"p{i} = t % {B}",f"carry = t / {B}"]
        body += ["p4 = carry","relation = 1"]+cmp("p","z",K+1,"relation")
        for _ in range(2):
            body += ["if relation == 2","require qhat > 0 else 106","qhat = qhat - 1","borrow = 0"]
            for i in range(K):
                body += [f"t = dd{i} + borrow",f"if p{i} >= t",f"p{i} = p{i} - t","borrow = 0","else",
                         f"p{i} = {B} + p{i} - t","borrow = 1","end"]
            body += ["require p4 >= borrow else 106","p4 = p4 - borrow","relation = 1"]+cmp("p","z",K+1,"relation")+["end"]
        body += ["require relation != 2 else 106","borrow = 0"]
        for i in range(K):
            body += [f"t = p{i} + borrow",f"if z{i} >= t",f"rem{i} = z{i} - t","borrow = 0","else",
                     f"rem{i} = {B} + z{i} - t","borrow = 1","end"]
        body += ["require z4 == p4 + borrow else 106","relation = 1"]+cmp("rem","dd",K,"relation")+["require relation == 0 else 106",f"qo{j} = qhat"]
    body += ["carry = 0"]
    for i in reversed(range(K)):
        body += [f"t = carry * {B} + rem{i}",f"rem{i} = t / factor","carry = t % factor"]
    body += ["require carry == 0 else 106"]
    for s in (1,2):
        body += [f"if sh{s} == 1",
                 f"require {word_or('rem',range(s))} == 0 else 106" if s>1 else "require rem0 == 0 else 106"]
        body += shift_words("rem",K,s,False)+["end"]
    body += [f"let rr{i} = rem{2*i} + rem{2*i+1} * {B}" for i in range(2)]
    body += ["relation = 1"]+cmp("rr","d",2,"relation")+["require relation == 0 else 106"]
    return body


def rounded(overflow):
    body=["if (rr0 | rr1) != 0","carry = 1"]
    for i in range(K):
        body += [f"t = qo{i} + carry",f"qo{i} = t % {B}",f"carry = t / {B}"]
    return body+[f"require carry == 0 else {overflow}","end"]


def kernel(kind):
    signed=kind=="signed"
    ceil=kind=="ceil"
    name="u128_i128_mul_div_floor" if signed else "u128_mul_div_ceil" if ceil else "u128_mul_div_floor_rem"
    body=split("a",2)+mutable_digits("b","bd",2)
    if signed:
        body += [f"let negative = bd3 / {S}","var nc = 0","var nt = 0","if negative == 1"]
        body += complement("bd","nc","nt")+["end"]
    body += [f"var n{i} = 0" for i in range(2*K)]+["var mc = 0","var mt = 0"]
    for i in range(K):
        body += ["mc = 0"]
        for j in range(K):
            body += [f"mt = ad{i} * bd{j} + n{i+j} + mc",f"n{i+j} = mt % {B}",f"mc = mt / {B}"]
        body += [f"n{i+K} = mc"]
    div=division_body()
    body += [line.replace("else 108","else 110") for line in div] if signed else div
    if signed:
        body += ["if negative == 1"]+rounded(110)
        body += [f"require qo3 <= {S} else 110",f"if qo3 == {S}",
                 f"require {word_or('qo',range(3))} == 0 else 110","end"]
        body += complement("qo","nc","nt")+["else",f"require qo3 < {S} else 110","end"]
    elif ceil:
        body += rounded(109)
    body += store("qo",2,"q")
    out=words("q",2)
    if not signed and not ceil:
        body += ["result.r0 = rr0","result.r1 = rr1"]
        out += words("r",2)
    return name,make(name,words("a",2)+words("b",2)+words("d",2),out,body,
         "Exact U256 intermediate, checked U128 or I128 result.").replace("tools/gen_limbs.py.","tools/gen_compact128.py.")


def generated():
    return dict(kernel(kind) for kind in ("floor","ceil","signed"))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    for name,content in generated().items():
        dest=ROOT/(name+".root")
        if args.check:assert dest.read_text()==content, f"generated source mismatch: {dest}"
        else:dest.write_text(content)

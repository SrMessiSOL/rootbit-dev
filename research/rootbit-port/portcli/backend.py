"""Portable radix-2^32 division backend adapted from Rootbit research math.
No Percolator-specific paths or protocol state.
"""
B=1<<32
K=4
S=B//2

def cmp(a, b, n, relation):
    # 0=less, 1=equal, 2=greater. Higher differing words overwrite lower.
    return [row for i in range(n) for row in (
        f"if {a}{i} < {b}{i}",
        f"{relation} = 0",
        "else",
        f"if {a}{i} > {b}{i}",
        f"{relation} = 2",
        "end",
        "end",
    )]

def shift_words(prefix, width, count, left):
    if left:
        order = reversed(range(width))
        return [f"{prefix}{i} = {prefix}{i-count}" if i>=count else f"{prefix}{i} = 0" for i in order]
    return [f"{prefix}{i} = {prefix}{i+count}" if i+count<width else f"{prefix}{i} = 0"
            for i in range(width)]

def word_or(prefix, indices):
    return "(" + " | ".join(f"{prefix}{i}" for i in indices) + ")"

def mutable_digits(source, dest, n=4):
    return [row for i in range(n) for row in (
        f"var {dest}{2*i} = {source}{i} % {B}",
        f"var {dest}{2*i+1} = {source}{i} / {B}",
    )]

def division_body(K=4):
    if K not in (4,8):raise ValueError("unsupported division width")
    D=K//2
    top=K-1
    # n0..n7 (U256 product); d0,d1 immutable denominator; qo0..qo3 quotient.
    body=[f"require {word_or('d',range(D))} != 0 else 100","var relation = 1"]
    body+=mutable_digits("d","dd",D)
    body += [f"var rem{i} = n{i+K}" for i in range(K)]
    body+=cmp("rem","dd",K,"relation")+["require relation == 0 else 108"]
    for s in ((4,2,1) if K==8 else (2,1)):
        body += [f"var sh{s} = 0",f"if {word_or('dd',range(K-s,K))} == 0" if s>1 else f"if dd{top} == 0",
                 f"require {word_or('n',range(2*K-s,2*K))} == 0 else 108" if s>1 else f"require n{2*K-1} == 0 else 108",
                 f"sh{s} = 1"]+shift_words("dd",K,s,True)+shift_words("n",2*K,s,True)+["end"]
    body += [f"require dd{top} != 0 else 106","var factor = 1",f"var leading = dd{top}"]
    for s in (16,8,4,2,1):
        body += [f"if leading < {B>>s}",f"leading = leading * {1<<s}",f"factor = factor * {1<<s}","end"]
    body += ["var t = 0","var carry = 0","var borrow = 0","var qhat = 0"]
    for p,n in (("dd",K),("n",2*K)):
        body += ["carry = 0"]
        for i in range(n):
            body += [f"t = {p}{i} * factor + carry",f"{p}{i} = t % {B}",f"carry = t / {B}"]
        body += ["require carry == 0 else 106"]
    body += [f"require dd{top} >= {S} else 106"]+[f"rem{i} = n{i+K}" for i in range(K)]
    body += ["relation = 1"]+cmp("rem","dd",K,"relation")+["require relation == 0 else 106"]
    body += [f"var z{i} = 0" for i in range(K+1)]+[f"var p{i} = 0" for i in range(K+1)]
    body += [f"var qo{i} = 0" for i in range(K)]
    for j in reversed(range(K)):
        body += [f"z0 = n{j}"]+[f"z{i+1} = rem{i}" for i in range(K)]
        body += [f"qhat = (z{K} * {B} + z{top}) / dd{top}",f"if qhat >= {B}",f"qhat = {B-1}","end","carry = 0"]
        for i in range(K):
            body += [f"t = qhat * dd{i} + carry",f"p{i} = t % {B}",f"carry = t / {B}"]
        body += [f"p{K} = carry","relation = 1"]+cmp("p","z",K+1,"relation")
        for _ in range(2):
            body += ["if relation == 2","require qhat > 0 else 106","qhat = qhat - 1","borrow = 0"]
            for i in range(K):
                body += [f"t = dd{i} + borrow",f"if p{i} >= t",f"p{i} = p{i} - t","borrow = 0","else",
                         f"p{i} = {B} + p{i} - t","borrow = 1","end"]
            body += [f"require p{K} >= borrow else 106",f"p{K} = p{K} - borrow","relation = 1"]+cmp("p","z",K+1,"relation")+["end"]
        body += ["require relation != 2 else 106","borrow = 0"]
        for i in range(K):
            body += [f"t = p{i} + borrow",f"if z{i} >= t",f"rem{i} = z{i} - t","borrow = 0","else",
                     f"rem{i} = {B} + z{i} - t","borrow = 1","end"]
        body += [f"require z{K} == p{K} + borrow else 106","relation = 1"]+cmp("rem","dd",K,"relation")+["require relation == 0 else 106",f"qo{j} = qhat"]
    body += ["carry = 0"]
    for i in reversed(range(K)):
        body += [f"t = carry * {B} + rem{i}",f"rem{i} = t / factor","carry = t % factor"]
    body += ["require carry == 0 else 106"]
    for s in ((1,2,4) if K==8 else (1,2)):
        body += [f"if sh{s} == 1",
                 f"require {word_or('rem',range(s))} == 0 else 106" if s>1 else "require rem0 == 0 else 106"]
        body += shift_words("rem",K,s,False)+["end"]
    body += [f"let rr{i} = rem{2*i} + rem{2*i+1} * {B}" for i in range(D)]
    body += ["relation = 1"]+cmp("rr","d",D,"relation")+["require relation == 0 else 106"]
    return body

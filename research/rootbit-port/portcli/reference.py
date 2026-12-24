"""Typed IR integer interpreter and an independent, pinned Percolator oracle."""
import itertools
import random
from .typed_ir import WIDTH,limits

class Rejected(ValueError):
    def __init__(self,status):
        self.status=status
        super().__init__(f"checked arithmetic rejection {status}")

def checked(v,t,status=201):
    lo,hi=limits(t)
    if not lo<=v<=hi:raise Rejected(status)
    return v

def cast(v,t):
    w=WIDTH[t];v%=1<<w
    return v-(1<<w) if t=="i128" and v>>127 else v

def evaluate(node,env):
    op=node.op;args=node.args;t=node.typ
    if op=="const":return args[0]
    if op=="name":return env[args[0]]
    if op=="if":return block(args[1] if evaluate(args[0],env) else args[2],dict(env))
    a=evaluate(args[0],env)
    if op=="cast":return cast(a,t)
    if op=="neg":return checked(-a,t)
    if op=="abs":return abs(a)
    if op=="not":return int(not a)
    if op=="&&":return int(bool(a) and bool(evaluate(args[1],env)))
    if op=="||":return int(bool(a) or bool(evaluate(args[1],env)))
    b=evaluate(args[1],env)
    if op=="+":return checked(a+b,t)
    if op=="-":return checked(a-b,t,202)
    if op=="*":return checked(a*b,t)
    if op=="mul_or":
        v=a*b;return v if v<=limits(t)[1] else evaluate(args[2],env)
    if op in ("/","%"):
        if not b:raise Rejected(100)
        return a//b if op=="/" else a%b
    if op=="==":return int(a==b)
    if op=="!=":return int(a!=b)
    if op=="<":return int(a<b)
    if op==">":return int(a>b)
    if op=="<=":return int(a<=b)
    if op==">=":return int(a>=b)
    raise ValueError(f"unknown interpreter operation {op}")

def block(stmts,env):
    for s in stmts:
        if s[0]=="let":env[s[1]]=evaluate(s[2],env)
        elif s[0]=="assert":
            if not evaluate(s[1],env):raise Rejected(200)
        elif s[0]=="result":return evaluate(s[1],env)
        elif s[0]=="early":
            if evaluate(s[1],env):return evaluate(s[2],env)
    raise ValueError("missing return path")

def run(params,ret,stmts,args):
    if len(params)!=len(args):raise ValueError("incorrect argument count")
    env={}
    for (name,t),v in zip(params,args):
        lo,hi=limits(t)
        if type(v) is not int or not lo<=v<=hi:raise ValueError("invalid typed input")
        env[name]=v
    try:return 0,checked(block(stmts,env),ret)
    except Rejected as e:return e.status,0

U=(1<<128)-1
I=(1<<127)-1
PERCO_NAMES={"mul_div_floor_u128","mul_div_ceil_u128","floor_div_signed_conservative_i128","fee_debt_u128_checked","saturating_mul_u128_u64","trade_account_requires_initial_margin"}

def percolator_math(name,args):
    # Independent mathematical contracts: no evaluation of generated IR
    # and no Rust toolchain required. Exact pinned Rust is a separate gate.
    if name in ("mul_div_floor_u128","mul_div_ceil_u128"):
        a,b,d=args
        if d==0:return 200,0
        p=a*b
        if p>U:return 201,0
        q,r=divmod(p,d)
        return 0,q+(name.endswith("ceil_u128") and r!=0)
    if name=="floor_div_signed_conservative_i128":
        n,d=args
        if d==0:return 200,0
        q=n//d
        if q< -I:return 200,0
        return 0,q
    if name=="trade_account_requires_initial_margin":return 0,int(abs(args[1])>=abs(args[0]))
    if name=="fee_debt_u128_checked":return 0,max(0,-args[0])
    if name=="saturating_mul_u128_u64":return 0,min(U,args[0]*args[1])
    raise ValueError("no independent Percolator oracle")

def edges(t):
    if t=="bool":return [0,1]
    lo,hi=limits(t)
    if t=="i128":return [lo,lo+1,-(1<<64),-1,0,1,1<<64,hi-1,hi]
    return list(dict.fromkeys(v for v in [0,1,2,(1<<32)-1,1<<32,(1<<64)-1,1<<64,hi-1,hi] if lo<=v<=hi))

def cases(params,samples,seed):
    rng=random.Random(seed);types=[t for _,t in params];all_edges=[edges(t) for t in types]
    rows=[]
    # Bounded deterministic Cartesian edge coverage, then correlated small
    # and full-width samples. No network state or protocol records.
    size=1
    for e in all_edges:size*=len(e)
    if size<=100:
        rows.extend(itertools.product(*all_edges))
    else:
        rows.extend(tuple(e[j%len(e)] for e in all_edges) for j in range(max(map(len,all_edges))))
        for i,t in enumerate(types):
            for e in all_edges[i]:
                row=[1 for _ in types];row[i]=e;rows.append(tuple(row))
            for e in all_edges[i]:
                row=[0 for _ in types];row[i]=e;rows.append(tuple(row))
        for _ in range(30):rows.append(tuple(rng.choice(e) for e in all_edges))
    for i in range(samples):
        row=[]
        for t in types:
            lo,hi=limits(t)
            if t=="bool":v=rng.randrange(2)
            elif i%3==0:v=rng.randrange(max(lo,-(1<<64)+1 if t=="i128" else 0),min(hi,(1<<64)-1)+1)
            elif i%3==1:v=rng.randrange(lo,hi+1)
            else:v=rng.choice(edges(t))
            row.append(v)
        rows.append(tuple(row))
    return list(dict.fromkeys(rows))

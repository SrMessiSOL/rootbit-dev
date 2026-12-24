"""Lower checked scalar IR to deterministic loop-free Rootbit source.

ABI: little endian u64 words; internally radix 2^32 digits. All panic
outcomes are mapped to documented custom errors. No account/token syscalls.
"""
from dataclasses import dataclass
import re
from .backend import B,division_body
from .typed_ir import WIDTH
from .parser import Unsupported

KEYWORDS={"let","var","require","if","else","end","narrow","u128"}
MASK64=(1<<64)-1
ERRORS={"assert":200,"overflow":201,"underflow":202,"division_zero":100,"bool_encoding":203}

@dataclass(frozen=True)
class Value:
    typ:str
    d:tuple

def nwords(typ):return 1 if typ in ("u64","bool") else 2

class Lower:
    def __init__(self):
        self.lines=[];self.counter=0;self.cache={}
    def emit(self,*lines):self.lines.extend(lines)
    def new(self):
        self.counter+=1;return f"v{self.counter}_"
    def val(self,typ,ds):
        return Value(typ,tuple(ds))
    def constant(self,typ,v):
        if typ=="bool":return self.val(typ,[str(int(v))])
        v&=(1<<WIDTH[typ])-1
        return self.val(typ,[str((v>>(32*i))&(B-1)) for i in range(4)])
    def scratch(self,typ,zero=True):
        n=self.new();d=tuple(n+str(i) for i in range(1 if typ=="bool" else 4))
        for v in d:self.emit(f"var {v} = 0")
        return Value(typ,d)
    def set(self,dest,src):
        if dest.typ!=src.typ:raise Unsupported("internal output type mismatch")
        self.emit(*(f"{a} = {b}" for a,b in zip(dest.d,src.d)))
    def branch(self,cond,yes,no=None):
        saved=dict(self.cache);self.emit(f"if {cond} == 1");yes()
        if no is not None:
            self.cache=dict(saved);self.emit("else");no()
        self.emit("end");self.cache=saved
    def compare(self,op,a,b):
        n=self.new();r=n+"rel";z=n+"bool"
        self.emit(f"var {r} = 1")
        for x,y in zip(a.d,b.d):
            self.emit(f"if {x} < {y}",f"{r} = 0","else",f"if {x} > {y}",f"{r} = 2","end","end")
        if a.typ=="i128":
            sa=n+"sa";sb=n+"sb";self.emit(f"let {sa} = {a.d[3]} / {B//2}",f"let {sb} = {b.d[3]} / {B//2}",
                f"if {sa} != {sb}",f"if {sa} == 1",f"{r} = 0","else",f"{r} = 2","end","end")
        rel={"==":f"{r} == 1","!=":f"{r} != 1","<":f"{r} == 0",">":f"{r} == 2","<=":f"{r} != 2",">=":f"{r} != 0"}[op]
        self.emit(f"var {z} = 0",f"if {rel}",f"{z} = 1","end")
        return self.val("bool",[z])
    def addsub(self,op,a,b):
        n=self.new();carry=n+"carry";tmp=n+"tmp";ds=[];width=WIDTH[a.typ]//32
        self.emit(f"var {carry} = 0",f"var {tmp} = 0")
        for i in range(width):
            d=n+str(i);ds.append(d)
            if op=="+":
                self.emit(f"{tmp} = {a.d[i]} + {b.d[i]} + {carry}",f"let {d} = {tmp} % {B}",f"{carry} = {tmp} / {B}")
            else:
                self.emit(f"{tmp} = {b.d[i]} + {carry}",f"var {d} = 0",f"if {a.d[i]} >= {tmp}",
                          f"{d} = {a.d[i]} - {tmp}",f"{carry} = 0","else",
                          f"{d} = {B} + {a.d[i]} - {tmp}",f"{carry} = 1","end")
        self.emit(f"require {carry} == 0 else {201 if op=='+' else 202}")
        return self.val(a.typ,ds+["0"]*(4-width))
    def multiply(self,a,b,fallback=None):
        width=WIDTH[a.typ]//32;n=self.new();tmp=n+"tmp";carry=n+"carry";ds=[n+str(i) for i in range(2*width)]
        self.emit(*(f"var {d} = 0" for d in ds),f"var {tmp} = 0",f"var {carry} = 0")
        for i in range(width):
            self.emit(f"{carry} = 0")
            for j in range(width):
                d=ds[i+j];self.emit(f"{tmp} = {a.d[i]} * {b.d[j]} + {d} + {carry}",f"{d} = {tmp} % {B}",f"{carry} = {tmp} / {B}")
            self.emit(f"{ds[i+width]} = {carry}")
        high="("+" | ".join(ds[width:])+")"
        if fallback is None:
            self.emit(f"require {high} == 0 else 201")
        else:
            self.emit(f"if {high} != 0",*(f"{ds[i]} = {fallback.d[i]}" for i in range(width)),"end")
        return self.val(a.typ,ds[:width]+["0"]*(4-width))
    def divrem(self,a,b):
        key=(a,b)
        if key in self.cache:return self.cache[key]
        p=self.new();self.emit(*(f"var {p}n{i} = {a.d[i] if i<4 else '0'}" for i in range(8)),
             f"let {p}d0 = {b.d[0]} + {b.d[1]} * {B}",f"let {p}d1 = {b.d[2]} + {b.d[3]} * {B}")
        rename=lambda m:m.group() if m.group() in KEYWORDS else p+m.group()
        for line in division_body():self.emit(re.sub(r"\b[a-zA-Z_][a-zA-Z_0-9]*\b",rename,line))
        q=self.val(a.typ,[p+"qo"+str(i) for i in range(4)]);r=self.val(a.typ,[p+"rem"+str(i) for i in range(4)])
        if a.typ=="u64":
            self.emit(f"require ({q.d[2]} | {q.d[3]} | {r.d[2]} | {r.d[3]}) == 0 else 201")
        self.cache[key]=(q,r);return q,r
    def negate(self,a,checked=True):
        n=self.new();carry=n+"carry";tmp=n+"tmp";ds=[]
        if checked:self.emit(f"if {a.d[3]} == {B//2}",
            f"require ({a.d[0]} | {a.d[1]} | {a.d[2]}) != 0 else 201","end")
        self.emit(f"var {carry} = 1",f"var {tmp} = 0")
        for i,d in enumerate(a.d):
            r=n+str(i);ds.append(r);self.emit(f"{tmp} = {B-1} - {d} + {carry}",f"let {r} = {tmp} % {B}",f"{carry} = {tmp} / {B}")
        return self.val(a.typ,ds)
    def expr(self,node,env):
        op=node.op;t=node.typ;args=node.args
        if op=="name":return env[args[0]]
        if op=="const":return self.constant(t,args[0])
        if op=="cast":
            a=self.expr(args[0],env)
            return self.val(t,a.d[:2]+("0","0") if t=="u64" else a.d)
        if op=="neg":return self.negate(self.expr(args[0],env))
        if op=="abs":
            a=self.expr(args[0],env);v=self.scratch("u128");self.set(v,self.val("u128",a.d))
            p=self.new()+"sign";self.emit(f"let {p} = {a.d[3]} / {B//2}")
            self.branch(p,lambda:self.set(v,self.val("u128",self.negate(a,False).d)))
            return v
        if op=="not":
            a=self.expr(args[0],env);p=self.new()+"bool";self.emit(f"let {p} = 1 - {a.d[0]}")
            return self.val("bool",[p])
        if op=="if":
            cond,yes,no=args;c=self.expr(cond,env);v=self.scratch(t)
            self.branch(c.d[0],lambda:self.block(yes,dict(env),v),lambda:self.block(no,dict(env),v))
            return v
        a=self.expr(args[0],env)
        if op in ("&&","||"):
            # Rust boolean operators short-circuit; RHS emitted inside a branch.
            v=self.scratch("bool");self.set(v,a)
            if op=="&&":self.branch(a.d[0],lambda:self.set(v,self.expr(args[1],env)))
            else:
                n=self.new()+"zero";self.emit(f"let {n} = 1 - {a.d[0]}")
                self.branch(n,lambda:self.set(v,self.expr(args[1],env)))
            return v
        b=self.expr(args[1],env)
        if op in ("==","!=","<",">","<=",">="):return self.compare(op,a,b)
        if op in ("+","-"):return self.addsub(op,a,b)
        if op in ("*","mul_or"):return self.multiply(a,b,self.expr(args[2],env) if op=="mul_or" else None)
        if op in ("/","%"):
            q,r=self.divrem(a,b);return q if op=="/" else r
        raise Unsupported(f"unimplemented IR op {op}")
    def block(self,stm,env,result):
        for i,s in enumerate(stm):
            if s[0]=="let":env[s[1]]=self.expr(s[2],env)
            elif s[0]=="assert":
                v=self.expr(s[1],env);self.emit(f"require {v.d[0]} == 1 else 200")
            elif s[0]=="result":
                self.set(result,self.expr(s[1],env));return
            elif s[0]=="early":
                cond=self.expr(s[1],env)
                self.branch(cond.d[0],lambda:self.set(result,self.expr(s[2],env)),
                            lambda:self.block(stm[i+1:],dict(env),result))
                return
            else:raise Unsupported("unsupported lowered statement")
        raise Unsupported("incomplete lowering")
    def program(self,name,params,ret,body):
        names=[];env={};header=[f"# Rootbit Port CLI generated pure arithmetic test kernel.",f"program port_{name}"]
        for i,(param,t) in enumerate(params):
            fields=[f"arg{i}_{j}" for j in range(nwords(t))]
            names.extend(fields)
            if t=="bool":
                self.emit(f"require {fields[0]} <= 1 else 203");env[param]=self.val(t,fields)
            else:
                ds=[]
                for f in fields:
                    p=self.new();self.emit(f"let {p}0 = {f} % {B}",f"let {p}1 = {f} / {B}")
                    ds.extend((p+"0",p+"1"))
                env[param]=self.val(t,ds+["0"]*(4-len(ds)))
        output=[f"value{j}" for j in range(nwords(ret))]
        header += ["input "+" ".join(f"{f}:u64" for f in names),"account result signer mut owned "+" ".join(f"{f}:u64" for f in output)]
        v=self.scratch(ret);self.block(body,env,v)
        if ret=="bool":self.emit("result.value0 = "+v.d[0])
        else:
            self.emit(*(f"result.value{j} = {v.d[2*j]} + {v.d[2*j+1]} * {B}" for j in range(len(output))))
        self.emit("accept")
        return "\n".join(header+self.lines)+"\n"

def lower(name,params,ret,body):return Lower().program(name,params,ret,body)

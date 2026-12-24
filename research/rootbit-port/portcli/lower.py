"""Checked value IR to deterministic Rootbit. Flattened ABI; no protocol accounts."""
from dataclasses import dataclass
import re
from .backend import B,division_body
from .types import WIDTH,SIGNED,Aggregate,EnumType,nwords,ndigits,limits,option_type,is_option,is_result
from .parser import Unsupported
from .typed_ir import Node

KEYWORDS={"let","var","require","if","else","end","narrow","u128"}
@dataclass(frozen=True)
class Value:
    typ:object
    d:tuple

@dataclass
class Cell:
    value:Value

class Lower:
    def __init__(self):
        self.lines=[];self.counter=0;self.cache={}
    def emit(self,*lines):
        self.lines.extend(lines)
        if len(self.lines)>40000:raise Unsupported("lowering expansion exceeds 40000 lines")
    def new(self):
        self.counter+=1;return f"v{self.counter}_"
    def val(self,t,ds):return Value(t,tuple(ds))
    def constant(self,t,v):
        if t=="bool" or isinstance(t,EnumType):return self.val(t,[str(int(v))])
        v&=(1<<WIDTH[t])-1
        return self.val(t,[str((v>>(32*i))&(B-1)) for i in range(ndigits(t))])
    def scratch(self,t):
        if isinstance(t,Aggregate):return self.val(t,[self.scratch(x) for _,x in t.fields])
        n=self.new();ds=[n+str(i) for i in range(ndigits(t))]
        self.emit(*(f"var {x} = 0" for x in ds))
        return self.val(t,ds)
    def set(self,dest,src):
        if dest.typ!=src.typ:raise Unsupported("internal output type mismatch")
        if isinstance(dest.typ,Aggregate):
            for a,b in zip(dest.d,src.d):self.set(a,b)
        else:self.emit(*(f"{a} = {b}" for a,b in zip(dest.d,src.d)))
    def branch(self,cond,yes,no=None):
        saved=dict(self.cache);self.emit(f"if {cond} == 1");yes()
        if no is not None:self.cache=dict(saved);self.emit("else");no()
        self.emit("end");self.cache=saved
    def compare(self,op,a,b):
        n=self.new();r=n+"rel";z=n+"bool";self.emit(f"var {r} = 1")
        for x,y in zip(a.d,b.d):
            self.emit(f"if {x} < {y}",f"{r} = 0","else",f"if {x} > {y}",f"{r} = 2","end","end")
        if a.typ in SIGNED:
            sa=n+"sa";sb=n+"sb";self.emit(f"let {sa} = {a.d[-1]} / {B//2}",f"let {sb} = {b.d[-1]} / {B//2}",f"if {sa} != {sb}",f"if {sa} == 1",f"{r} = 0","else",f"{r} = 2","end","end")
        rel={"==":f"{r} == 1","!=":f"{r} != 1","<":f"{r} == 0",">":f"{r} == 2","<=":f"{r} != 2",">=":f"{r} != 0"}[op]
        self.emit(f"var {z} = 0",f"if {rel}",f"{z} = 1","end")
        return self.val("bool",[z])
    def addsub(self,op,a,b,fallback=None,as_option=False):
        n=self.new();carry=n+"carry";tmp=n+"tmp";ds=[];width=ndigits(a.typ)
        self.emit(f"var {carry} = 0",f"var {tmp} = 0")
        for i in range(width):
            d=n+str(i);ds.append(d);base=1<<min(32,WIDTH[a.typ]-32*i)
            if op=="+":
                self.emit(f"{tmp} = {a.d[i]} + {b.d[i]} + {carry}",f"var {d} = {tmp} % {base}",f"{carry} = {tmp} / {base}")
            else:
                self.emit(f"{tmp} = {b.d[i]} + {carry}",f"var {d} = 0",f"if {a.d[i]} >= {tmp}",f"{d} = {a.d[i]} - {tmp}",f"{carry} = 0","else",f"{d} = {base} + {a.d[i]} - {tmp}",f"{carry} = 1","end")
        if a.typ in SIGNED:
            sa,sb,sr,fail=(n+x for x in ("sa","sb","sr","fail"))
            self.emit(f"let {sa} = {a.d[-1]} / {B//2}",f"let {sb} = {b.d[-1]} / {B//2}",f"let {sr} = {ds[-1]} / {B//2}",f"var {fail} = 0",f"if {sa} {'==' if op=='+' else '!='} {sb}",f"if {sr} != {sa}",f"{fail} = 1","end","end")
            carry=fail
        if as_option:return self.checked_option(self.val(a.typ,ds),carry)
        if fallback is None:self.emit(f"require {carry} == 0 else {201 if op=='+' or a.typ in SIGNED else 202}")
        else:self.emit(f"if {carry} != 0",*(f"{d} = {f}" for d,f in zip(ds,fallback.d)),"end")
        return self.val(a.typ,ds)
    def multiply(self,a,b,fallback=None,widen=False,as_option=False):
        width=ndigits(a.typ);n=self.new();tmp=n+"tmp";carry=n+"carry"
        # Compile-time known-zero upper limbs: preserve exact product, omit
        # useless schoolbook rows. No data-dependent width assumption.
        def used(v):
            m=len(v.d)
            while m>1 and v.d[m-1]=="0":m-=1
            return m
        wa,wb=(used(a),used(b)) if widen else (width,width)
        ds=[n+str(i) for i in range(wa+wb)]
        self.emit(*(f"var {d} = 0" for d in ds),f"var {tmp} = 0",f"var {carry} = 0")
        for i in range(wa):
            self.emit(f"{carry} = 0")
            for j in range(wb):
                d=ds[i+j];self.emit(f"{tmp} = {a.d[i]} * {b.d[j]} + {d} + {carry}",f"{d} = {tmp} % {B}",f"{carry} = {tmp} / {B}")
            self.emit(f"{ds[i+wb]} = {carry}")
        if widen:return self.val("U512",ds+["0"]*(16-len(ds)))
        topbits=WIDTH[a.typ]%32
        if topbits:
            flag=n+"small";self.emit(f"let {flag} = {ds[width-1]} / {1<<topbits}");high="("+" | ".join(ds[width:]+[flag])+")"
        else:high="("+" | ".join(ds[width:])+")"
        if as_option:return self.checked_option(self.val(a.typ,ds[:width]),high)
        if fallback is None:self.emit(f"require {high} == 0 else 201")
        else:self.emit(f"if {high} != 0",*(f"{ds[i]} = {fallback.d[i]}" for i in range(width)),"end")
        return self.val(a.typ,ds[:width])
    def checked_option(self,value,failed):
        t=option_type(value.typ);v=self.scratch(t)
        self.emit(f"if {failed} == 0")
        self.set(v.d[0],self.constant("bool",1));self.set(v.d[1],value)
        self.emit("end")
        return v
    def divrem(self,a,b,out_type=None):
        t=out_type or a.typ;key=(a,b,t)
        if key in self.cache:return self.cache[key]
        # Radix-2^32 single-digit long division. The intermediate is bounded
        # by (d-1)*2^32+(2^32-1) <= u64::MAX. Applies to any source function.
        if all(d.isdecimal() for d in b.d):
            denominator=sum(int(d)<<(32*i) for i,d in enumerate(b.d))
            if 0<denominator<B:
                p=self.new();rem=p+"rem";tmp=p+"tmp";q=[]
                self.emit(f"var {rem} = 0",f"var {tmp} = 0")
                for i in reversed(range(len(a.d))):
                    digit=p+"q"+str(i);q.insert(0,digit)
                    self.emit(f"{tmp} = {rem} * {B} + {a.d[i]}",f"let {digit} = {tmp} / {denominator}",f"{rem} = {tmp} % {denominator}")
                n=ndigits(t)
                if len(q)>n:self.emit(f"require ({' | '.join(q[n:])}) == 0 else 201")
                q=q[:n]+["0"]*max(0,n-len(q))
                out=(self.val(t,q),self.val(t,[rem]+["0"]*(n-1)))
                self.cache[key]=out;return out
        k=8 if t=="U256" else 4
        ds=a.d+("0",)*(2*k-len(a.d));bs=b.d+("0",)*(k-len(b.d))
        if len(ds)!=2*k or len(bs)!=k:raise Unsupported("unsupported wide division shape")
        p=self.new();self.emit(*(f"var {p}n{i} = {d}" for i,d in enumerate(ds)),*(f"let {p}d{i} = {bs[2*i]} + {bs[2*i+1]} * {B}" for i in range(k//2)))
        rename=lambda m:m.group() if m.group() in KEYWORDS else p+m.group()
        for line in division_body(k):
            # For a too-wide quotient map the backend's overflow guard to the
            # same mathematical overflow status used by checked Rust kernels.
            if line.endswith("else 108"):line=line[:-3]+"201"
            self.emit(re.sub(r"\b[a-zA-Z_][a-zA-Z_0-9]*\b",rename,line))
        n=ndigits(t);q=[p+"qo"+str(i) for i in range(k)];r=[p+"rem"+str(i) for i in range(k)]
        if n<k:self.emit(f"require ({' | '.join(q[n:]+r[n:])}) == 0 else 201")
        if WIDTH[t]%32:self.emit(f"require {q[n-1]} < {1<<(WIDTH[t]%32)} else 201",f"require {r[n-1]} < {1<<(WIDTH[t]%32)} else 201")
        out=(self.val(t,q[:n]),self.val(t,r[:n]));self.cache[key]=out;return out
    def negate(self,a,checked=True):
        n=self.new();carry=n+"carry";tmp=n+"tmp";ds=[]
        if checked:self.emit(f"if {a.d[-1]} == {B//2}",f"require ({' | '.join(a.d[:-1])}) != 0 else 201","end")
        self.emit(f"var {carry} = 1",f"var {tmp} = 0")
        for i,d in enumerate(a.d):
            r=n+str(i);ds.append(r);self.emit(f"{tmp} = {B-1} - {d} + {carry}",f"let {r} = {tmp} % {B}",f"{carry} = {tmp} / {B}")
        return self.val(a.typ,ds)
    def convert(self,t,a,checked=False):
        n=ndigits(t);ds=list(a.d[:n])+["0"]*max(0,n-len(a.d))
        if checked and len(a.d)>n:self.emit(f"require ({' | '.join(a.d[n:])}) == 0 else 201")
        if WIDTH[t]%32:
            p=self.new()+"narrow";self.emit(f"let {p} = {ds[-1]} % {1<<(WIDTH[t]%32)}");ds[-1]=p
        return self.val(t,ds)
    def expr(self,node,env):
        op=node.op;t=node.typ;args=node.args
        if op=="name":
            v=env[args[0]]
            if isinstance(v,Cell):
                copy=self.scratch(v.value.typ);self.set(copy,v.value);return copy
            return v
        if op=="const":return self.constant(t,args[0])
        if op=="none":return self.scratch(t)
        if op=="some":
            a=self.expr(args[0],env);return self.val(t,(self.constant("bool",1),a))
        if op in ("ok","err"):
            a=self.expr(args[0],env);v=self.scratch(t)
            if op=="ok":self.set(v.d[0],self.constant("bool",1));self.set(v.d[1],a)
            else:self.set(v.d[2],a)
            return v
        if op=="option_then":
            opt=self.expr(args[0],env);v=self.scratch(t)
            def yes():
                local=dict(env);local[args[1]]=opt.d[1];self.set(v,self.expr(args[2],local))
            self.branch(opt.d[0].d[0],yes);return v
        if op=="narrow_option":
            a=self.expr(args[0],env);v=self.scratch(t)
            self.emit(f"if ({' | '.join(a.d[4:])}) == 0")
            self.set(v.d[0],self.constant("bool",1));self.set(v.d[1],self.val("u128",a.d[:4]));self.emit("end");return v
        if op in ("min","max"):
            a,b=(self.expr(x,env) for x in args);v=self.scratch(t)
            cond=self.compare("<=" if op=="min" else ">=",a,b)
            self.branch(cond.d[0],lambda:self.set(v,a),lambda:self.set(v,b));return v
        if op=="ok_or":
            a=self.expr(args[0],env);err=self.expr(args[1],env);v=self.scratch(t)
            def yes():self.set(v.d[0],self.constant("bool",1));self.set(v.d[1],a.d[1])
            self.branch(a.d[0].d[0],yes,lambda:self.set(v.d[2],err));return v
        if op=="match":
            subject=self.expr(args[0],env);arms=args[1];v=self.scratch(t)
            def rec(i):
                pat,e=arms[i]
                if i==len(arms)-1 or pat is None:self.set(v,self.expr(e,env));return
                cond=self.compare("==",subject,self.expr(pat,env))
                self.branch(cond.d[0],lambda:self.set(v,self.expr(e,env)),lambda:rec(i+1))
            rec(0);return v
        if op=="aggregate":
            fields={k:self.expr(e,env) for k,e in args}
            return self.val(t,[fields[k] for k,_ in t.fields])
        if op=="index":
            a=self.expr(args[0],env);index=self.expr(args[1],env);v=self.scratch(t)
            self.index_each(index,len(a.d),lambda i:self.set(v,a.d[i]))
            return v
        if op=="field":
            a=self.expr(args[0],env);return a.d[[k for k,_ in a.typ.fields].index(args[1])]
        if op in ("call","mutcall"):
            _,actual,params,body=args[:4];refs=dict(args[4]) if op=="mutcall" else {}
            local={p:env[refs[p]] if p in refs else self.expr(x,env) for (p,_),x in zip(params,actual)}
            v=self.scratch(t);self.block(body,local,v)
            if refs:self.cache.clear()
            return v
        if op in ("cast","widen","narrow"):return self.convert(t,self.expr(args[0],env),op=="narrow")
        if op=="sign_extend":
            a=self.expr(args[0],env);p=self.new()+"sign";self.emit(f"let {p} = ({a.d[-1]} / {B//2}) * {B-1}")
            return self.val(t,a.d+(p,)*(ndigits(t)-len(a.d)))
        if op=="popcount":
            a=self.expr(args[0],env);n=self.new()+"count";self.emit(f"var {n} = 0")
            for i,d in enumerate(a.d):
                for j in range(min(32,WIDTH[a.typ]-32*i)):
                    self.emit(f"{n} = {n} + ({d} / {1<<j}) % 2")
            return self.val(t,[n])
        if op=="bitnot":
            a=self.expr(args[0],env);ds=[]
            for i,d in enumerate(a.d):
                p=self.new()+"inv";self.emit(f"let {p} = {(1<<min(32,WIDTH[t]-i*32))-1} - {d}");ds.append(p)
            return self.val(t,ds)
        if op=="neg_option":
            a=self.expr(args[0],env);failed=self.compare("==",a,self.constant(a.typ,limits(a.typ)[0]))
            return self.checked_option(self.negate(a,False),failed.d[0])
        if op=="wide_new":
            a,b=(self.expr(x,env) for x in args);return self.val(t,a.d+b.d)
        if op=="wide_mul":
            a,b=(self.expr(x,env) for x in args);return self.multiply(a,b,widen=True)
        if op in ("wide_divrem","wide_divrem_option"):
            a,b=(self.expr(x,env) for x in args)
            if op=="wide_divrem":return self.val(t,self.divrem(a,b,"U256"))
            self.emit(f"require ({' | '.join(b.d)}) != 0 else 200")
            hi=self.val("U256",a.d[8:]);fits=self.compare("<",hi,b);out=self.scratch(t)
            def yes():
                self.set(out.d[0],self.constant("bool",1))
                self.set(out.d[1],self.val(t.fields[1][1],self.divrem(a,b,"U256")))
            self.branch(fits.d[0],yes);return out
        if op in ("lo","hi"):
            a=self.expr(args[0],env);return self.val(t,a.d[:4] if op=="lo" else a.d[4:])
        if op=="neg":return self.negate(self.expr(args[0],env))
        if op in ("abs","wide_abs"):
            a=self.expr(args[0],env)
            if op=="wide_abs":
                failed=self.compare("==",a,self.constant(a.typ,limits(a.typ)[0]));self.emit(f"require {failed.d[0]} == 0 else 200")
            v=self.scratch(t);self.set(v,self.val(t,a.d))
            p=self.new()+"sign";self.emit(f"let {p} = {a.d[-1]} / {B//2}")
            self.branch(p,lambda:self.set(v,self.val(t,self.negate(a,False).d)));return v
        if op=="signum":
            a=self.expr(args[0],env);v=self.scratch("i128")
            nz=self.compare("!=",a,self.constant("i128",0));negative=self.compare("<",a,self.constant("i128",0))
            self.branch(nz.d[0],lambda:self.branch(negative.d[0],lambda:self.set(v,self.constant("i128",-1)),lambda:self.set(v,self.constant("i128",1))))
            return v
        if op=="not":
            a=self.expr(args[0],env);p=self.new()+"bool";self.emit(f"let {p} = 1 - {a.d[0]}");return self.val("bool",[p])
        if op=="if":
            cond,yes,no=args;c=self.expr(cond,env);v=self.scratch(t)
            self.branch(c.d[0],lambda:self.block(yes,dict(env),v),lambda:self.block(no,dict(env),v));return v
        if op=="arith_option":
            symbol,x,y=args;a,b=(self.expr(e,env) for e in (x,y))
            return self.multiply(a,b,as_option=True) if symbol=="*" else self.addsub(symbol,a,b,as_option=True)
        if op=="arith_or":
            symbol,x,y,f=args;a,b,fb=(self.expr(e,env) for e in (x,y,f))
            return self.multiply(a,b,fb) if symbol=="*" else self.addsub(symbol,a,b,fb)
        a=self.expr(args[0],env)
        if op in ("&&","||"):
            v=self.scratch("bool");self.set(v,a)
            if op=="&&":self.branch(a.d[0],lambda:self.set(v,self.expr(args[1],env)))
            else:
                n=self.new()+"zero";self.emit(f"let {n} = 1 - {a.d[0]}");self.branch(n,lambda:self.set(v,self.expr(args[1],env)))
            return v
        b=self.expr(args[1],env)
        if op in ("==","!=","<",">","<=",">="):return self.compare(op,a,b)
        if op in ("&","|","^"):return self.bitwise(op,a,b)
        if op in (">>","<<"):
            # Fixed binary shift stages on two 32-bit limbs. Each
            # intermediate fits u64; shifts discard out-shifted bits.
            valid=self.compare("<",b,self.constant(b.typ,64));self.emit(f"require {valid.d[0]} == 1 else 204")
            v=self.scratch(t);self.set(v,a)
            for j in range(6):
                step=1<<j;p=self.new()
                self.emit(f"if ({b.d[0]} / {step}) % 2 == 1")
                lo,hi=v.d
                if step==32:
                    self.emit(f"{lo} = {hi}",f"{hi} = 0") if op==">>" else self.emit(f"{hi} = {lo}",f"{lo} = 0")
                elif op==">>":
                    self.emit(f"{lo} = {lo} / {1<<step} + ({hi} % {1<<step}) * {1<<(32-step)}",f"{hi} = {hi} / {1<<step}")
                else:
                    self.emit(f"{hi} = ({hi} * {1<<step}) % {B} + {lo} / {1<<(32-step)}",f"{lo} = ({lo} * {1<<step}) % {B}")
                self.emit("end")
            return v
        if op in ("+","-"):return self.addsub(op,a,b)
        if op=="*":return self.multiply(a,b)
        if op in ("/","%"):
            q,r=self.divrem(a,b);return q if op=="/" else r
        raise Unsupported(f"unimplemented IR op {op}")
    def bitwise(self,op,a,b):
        ds=[]
        for x,y in zip(a.d,b.d):
            p=self.new()+"bit";self.emit(f"let {p} = {x} {op} {y}");ds.append(p)
        return self.val(a.typ,ds)
    def index_each(self,index,count,fn):
        valid=self.compare("<",index,self.constant(index.typ,count))
        self.emit(f"require {valid.d[0]} == 1 else 204")
        for j in range(count):
            cond=self.compare("==",index,self.constant(index.typ,j))
            self.branch(cond.d[0],lambda j=j:fn(j))
    def assign_place(self,dest,path,rhs,env,operator=None):
        if not path:self.set(dest,self.bitwise(operator,dest,rhs) if operator else rhs);return
        k,*rest=path
        if isinstance(k,int):self.assign_place(dest.d[k],rest,rhs,env,operator)
        else:
            idx=self.expr(k,env)
            self.index_each(idx,len(dest.d),lambda j:self.assign_place(dest.d[j],rest,rhs,env,operator))
    def block(self,stm,env,result,continuation=None):
        for i,s in enumerate(stm):
            if s[0] in ("let","mutlet"):
                v=self.expr(s[2],env)
                if s[0]=="mutlet":
                    cell=self.scratch(v.typ);self.set(cell,v);v=Cell(cell)
                if s[1]!="_":env[s[1]]=v
            elif s[0]=="own_param":
                v=env[s[1]];cell=self.scratch(v.typ);self.set(cell,v);env[s[1]]=Cell(cell)
            elif s[0] in ("assign","assign_bits"):
                _,n,path,node=s[:4];rhs=self.expr(node,env);self.assign_place(env[n].value,path,rhs,env,s[4] if s[0]=="assign_bits" else None);self.cache.clear()
            elif s[0]=="loop":
                _,name,t,lo,hi,inner,while_mode=s
                def advance(j):
                    if j==hi:
                        if while_mode:self.set(env[name].value,self.constant(t,hi))
                        self.block(stm[i+1:],dict(env),result,continuation);return
                    local=dict(env);local[name]=self.constant(t,j)
                    self.block(inner,local,result,lambda:advance(j+1))
                advance(lo);return
            elif s[0]=="effect_if":
                cond=self.expr(s[1],env)
                def rest():self.block(stm[i+1:],dict(env),result,continuation)
                self.branch(cond.d[0],lambda:self.block(s[2],dict(env),result,rest),lambda:self.block(s[3],dict(env),result,rest));return
            elif s[0]=="destructure":
                v=self.expr(s[2],env)
                for n,a in zip(s[1],v.d):
                    if n!="_":env[n]=a
            elif s[0] in ("trylet","trydestructure","trystmt"):
                v=self.expr(s[2],env)
                def yes():
                    local=dict(env)
                    if s[0]=="trylet":
                        if s[1]!="_":local[s[1]]=v.d[1]
                    elif s[0]=="trydestructure":
                        for n,a in zip(s[1],v.d[1].d):
                            if n!="_":local[n]=a
                    self.block(stm[i+1:],local,result,continuation)
                def no():
                    blank=self.scratch(result.typ)
                    if is_result(result.typ):self.set(blank.d[2],v.d[2])
                    self.set(result,blank)
                self.branch(v.d[0].d[0],yes,no);return
            elif s[0]=="assert":
                v=self.expr(s[1],env);self.emit(f"require {v.d[0]} == 1 else 200")
            elif s[0]=="result":self.set(result,self.expr(s[1],env));return
            elif s[0]=="iflet_early":
                v=self.expr(s[2],env)
                def yes():
                    local=dict(env);local[s[1]]=v.d[1];self.block(s[3],local,result)
                self.branch(v.d[0].d[0],yes,lambda:self.block(stm[i+1:],dict(env),result,continuation));return
            elif s[0]=="early":
                cond=self.expr(s[1],env)
                self.branch(cond.d[0],lambda:self.set(result,self.expr(s[2],env)),lambda:self.block(stm[i+1:],dict(env),result,continuation));return
            else:raise Unsupported("unsupported lowered statement")
        if continuation is not None:continuation();return
        raise Unsupported("incomplete lowering")
    def input(self,t,fields):
        if isinstance(t,Aggregate):
            vals=[];i=0
            for _,x in t.fields:
                w=nwords(x);vals.append(self.input(x,fields[i:i+w]));i+=w
            return self.val(t,vals)
        if t=="bool" or isinstance(t,EnumType):self.emit(f"require {fields[0]} <= {limits(t)[1]} else 203");return self.val(t,fields)
        if WIDTH[t]<64:self.emit(f"require {fields[0]} <= {limits(t)[1]} else 203")
        ds=[]
        for f in fields:
            p=self.new();self.emit(f"let {p}0 = {f} % {B}");ds.append(p+"0")
            if len(ds)<ndigits(t):self.emit(f"let {p}1 = {f} / {B}");ds.append(p+"1")
        return self.val(t,ds)
    def output(self,v):
        if isinstance(v.typ,Aggregate):return [expr for x in v.d for expr in self.output(x)]
        if v.typ=="bool" or len(v.d)==1:return [v.d[0]]
        return [f"{v.d[i]} + {v.d[i+1]} * {B}" for i in range(0,len(v.d),2)]
    def program(self,name,params,ret,body):
        names=[];env={};header=["# Rootbit Port CLI generated pure value test kernel.",f"program port_{name}"]
        if sum(nwords(t) for _,t in params)>64:raise Unsupported("input ABI exceeds 64 words")
        for i,(param,t) in enumerate(params):
            fields=[f"arg{i}_{j}" for j in range(nwords(t))];names.extend(fields);env[param]=self.input(t,fields)
        output=[f"value{j}" for j in range(nwords(ret))]
        header+=["input "+" ".join(f"{f}:u64" for f in names),"account result signer mut owned "+" ".join(f"{f}:u64" for f in output)]
        v=self.scratch(ret);self.block(body,env,v)
        self.emit(*(f"result.{f} = {x}" for f,x in zip(output,self.output(v))),"accept")
        return "\n".join(header+self.lines)+"\n"

def lower(name,params,ret,body):return Lower().program(name,params,ret,body)

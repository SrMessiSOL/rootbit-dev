"""Typed, immutable Rust value IR and conservative same-module resolver."""
from dataclasses import dataclass
from .parser import Unsupported,Parser,parse,struct_inventory,enum_inventory,inherent_methods
from .linker import module_items
from .types import WIDTH,SIGNED,PRIMITIVE,Aggregate,EnumType,tuple_type,array_type,is_array,option_type,is_option,result_type as result_type_of,is_result,is_variant,limits,nwords

NUM=set(WIDTH)
UNSIGNED=set(WIDTH)-SIGNED
COMPARISONS={"==","!=","<",">","<=",">="}
WIDE={"U256","U512","I256"}

@dataclass(frozen=True)
class Node:
    typ:object
    op:str
    args:tuple

def check(ok,msg):
    if not ok:raise Unsupported(msg)

def const(t,v):
    lo,hi=limits(t)
    check(lo<=v<=hi,f"literal out of range for {t}")
    return Node(t,"const",(v,))

class Resolver:
    def __init__(self,functions=(),source="",wide=False,production=False):
        self.functions={};self.duplicate=set();self.cache={};self.active=[];self.wide=wide;self.production=production
        self.raw,self.blocked=struct_inventory(source,production) if source else ({},set())
        self.enums,enum_blocked=enum_inventory(source,production) if source else ({},set())
        self.blocked|=enum_blocked
        self.structs={};self.resolving=set()
        self.mods,self.import_specs,self.constants,self.ambiguous_constants=module_items(source) if source else (set(),[],{},set())
        self.imports={};self.const_imports={};self.constant_cache={};self.constant_active=set()
        for f in functions:
            if f.name in self.functions:self.duplicate.add(f.name)
            self.functions[f.name]=f
        self.types=(set(self.raw)|set(self.enums))-self.blocked
        if wide:self.types|=WIDE
        self.types.add("usize")
        if production:
            self.types.add("V16ActiveBitmap") if "pub type V16ActiveBitmap = [u64; V16_ACTIVE_BITMAP_WORDS];" in source else None
            if "pub type V16Result<T> = core::result::Result<T, V16Error>;" in source:self.types.add("V16Result")
        owners=set(self.raw)-self.blocked
        if production and "struct V16Core;" in source:owners.add("V16Core")
        self.methods,self.receivers,amb=inherent_methods(source,owners) if source else ({},{},set())
        self.duplicate|=amb;self.functions.update(self.methods)
    def method_label(self,t,m):
        label=t.name+"::"+m if isinstance(t,Aggregate) else ""
        return label if label in self.methods and self.receivers.get(label) else None
    def bind(self,name,target,module,is_const):
        table=self.const_imports if is_const else self.imports
        if name in table or name in self.functions or name in self.constants:
            self.duplicate.add(name);self.ambiguous_constants.add(name);return
        table[name]=(target,module)
    def has_call(self,name):return name in self.functions or name in self.imports
    def call_label(self,name):return "crate::"+self.imports[name][1]+"::"+name if name in self.imports else name
    def has_constant(self,name):return name in self.constants or name in self.const_imports
    def constant(self,name):
        check(name not in self.ambiguous_constants,"ambiguous constant")
        if name in self.const_imports:return self.const_imports[name][0].constant(name)
        if name in self.constant_cache:return self.constant_cache[name]
        check(name in self.constants and name not in self.constant_active,"unknown/recursive constant "+name)
        self.constant_active.add(name)
        try:
            raw,_=self.constants[name];p=Parser(raw,self.types);p.need(name);p.need(":");t=self.resolve_type(p.typ());p.need("=");expr=p.expr();p.eof()
            check(t in NUM or t=="bool","unsupported constant type")
            node=type_expr(expr,{},t,self)
            def valid(n):
                return n.op in {"const","cast","+","-","*","/","%","neg","not"} and all(valid(x) for x in n.args if isinstance(x,Node))
            check(valid(node),"unsupported constant expression")
            from .reference import evaluate,Rejected
            try:v=evaluate(node,{})
            except Rejected:raise Unsupported("constant arithmetic rejection")
            out=const(t,v);self.constant_cache[name]=out;return out
        finally:self.constant_active.remove(name)
    def resolve_type(self,t):
        if isinstance(t,(Aggregate,EnumType)):return t
        if isinstance(t,tuple) and t[0]=="array":
            n=static_int(t[2],self)
            check(1<=n<=32,"fixed array size must be 1..32")
            out=array_type(self.resolve_type(t[1]),n);check(nwords(out)<=32,"array exceeds ABI limit");return out
        if t=="V16ActiveBitmap" and self.production and t in self.types:
            return self.resolve_type(("array","u64",("name","V16_ACTIVE_BITMAP_WORDS")))
        if isinstance(t,tuple) and t[0]=="result":
            ok,err=self.resolve_type(t[1]),self.resolve_type(t[2])
            check(isinstance(err,EnumType),"Result error must be a unit enum")
            out=result_type_of(ok,err);check(nwords(out)<=32,"Result exceeds ABI limit");return out
        if isinstance(t,tuple) and t[0]=="option":
            check("Option" not in self.raw and "Option" not in self.blocked,"shadowed Option")
            v=self.resolve_type(t[1]);check(nwords(v)<32,"Option exceeds ABI limit");return option_type(v)
        if isinstance(t,tuple) and t[0]=="tuple":
            out=tuple_type(tuple(self.resolve_type(x) for x in t[1]));check(nwords(out)<=32,"aggregate exceeds 32 ABI words");return out
        if t in PRIMITIVE or (self.wide and t in WIDE) or t=="usize":return t
        if t in self.enums and t not in self.blocked:return EnumType(t,self.enums[t])
        check(t in self.types and t not in self.blocked,f"unsupported type {t}")
        if t in self.structs:return self.structs[t]
        check(t not in self.resolving,"recursive record type")
        self.resolving.add(t)
        try:
            p=Parser(self.raw[t],self.types);fields=[]
            while p.peek()!="<eof>":
                p.eat("pub");name=p.name();p.need(":");ft=self.resolve_type(p.typ())
                check(name not in [k for k,_ in fields],"duplicate record field");fields.append((name,ft))
                if not p.eat(","):break
            p.eof();check(fields,"empty record unsupported")
            out=Aggregate(t,tuple(fields));check(nwords(out)<=32,"aggregate exceeds 32 ABI words")
            self.structs[t]=out;return out
        finally:self.resolving.remove(t)
    def parse(self,f):
        check(f.name not in self.duplicate,"ambiguous duplicate function")
        p=parse(f,self.types)
        p.params=[(n,self.resolve_type(t)) for n,t in p.params];p.ret=self.resolve_type(p.ret)
        return p
    def resolve(self,name,allow_ref=False):
        if name in self.imports:
            check(not allow_ref,"mutable borrow across modules unsupported")
            check(name not in self.duplicate,"ambiguous imported function");return self.imports[name][0].resolve(name)
        check(name in self.functions and name not in self.duplicate,f"unknown/ambiguous same-module call {name}")
        key=(name,allow_ref)
        if key in self.cache:return self.cache[key]
        check(name not in self.active,"recursive calls unsupported")
        check(len(self.active)<12,"call-depth limit")
        self.active.append(name)
        try:
            # Explicit, pinned library-body binding: not source-translated.
            if self.wide and name=="div_rem_u256":
                f=self.functions[name];raw_ps,raw_rt=Parser(f.head,self.types).signature()
                ps=[(n,self.resolve_type(t)) for n,t in raw_ps];rt=self.resolve_type(raw_rt)
                check(ps==[("num","U256"),("den","U256")] and rt==tuple_type(("U256","U256")),"wide adapter signature drift")
                a,b=(Node(t,"name",(n,)) for n,t in ps)
                body=(("result",Node(rt,"wide_divrem",(a,b,))),)
                res=(ps,rt,body)
            else:
                p=self.parse(self.functions[name]);res=type_function(p,self,allow_ref)
            self.cache[key]=res;return res
        finally:self.active.pop()

def static_int(e,r):
    from .reference import evaluate,Rejected
    n=type_expr(e,{},hint(e,{},r) or "usize",r)
    check(n.typ in UNSIGNED,"static integer bound required")
    def valid(x):return x.op in {"const","cast","+","-","*","/","%"} and all(valid(a) for a in x.args if isinstance(a,Node))
    check(valid(n),"nonconstant loop/array bound")
    try:return evaluate(n,{})
    except Rejected:raise Unsupported("static bound arithmetic failed")

def hint(e,env,r):
    op=e[0]
    if op=="literal":return e[2]
    if op in ("constant","variant"):return r.resolve_type(e[1])
    if op=="name":return env.get(e[1]) if e[1] in env else r.constant(e[1]).typ if r.has_constant(e[1]) else None
    if op=="bool":return "bool"
    if op=="cast":return r.resolve_type(e[2])
    if op=="struct":return r.resolve_type(e[1])
    if op=="tuple":
        ts=tuple(hint(x,env,r) for x in e[1]);return tuple_type(ts) if all(t is not None for t in ts) else None
    if op in ("array","repeat"):
        xs=e[1] if op=="array" else (e[1],)
        ty=next((hint(x,env,r) for x in xs if hint(x,env,r) is not None),None)
        n=len(xs) if op=="array" else static_int(e[2],r)
        return array_type(ty,n) if ty and 1<=n<=32 else None
    if op=="index":
        t=hint(e[1],env,r);return t.fields[0][1] if is_array(t) else None
    if op=="field":
        t=hint(e[1],env,r)
        if isinstance(t,Aggregate):return dict(t.fields).get(e[2])
    if op=="try":
        t=hint(e[1],env,r);return t.fields[1][1] if is_variant(t) else None
    if op=="match":
        for _,x in e[2]:
            t=hint(x,env,r)
            if t:return t
    if op=="call":
        f=e[1]
        if f==("name","Some") and len(e[2])==1:
            t=hint(e[2][0],env,r);return option_type(t) if t is not None else None
        if f[0]=="name" and f[1] not in env and r.has_call(f[1]):return r.resolve(f[1])[1]
        if f[0]=="path" and f[1]+"::"+f[2] in r.methods:return r.resolve(f[1]+"::"+f[2])[1]
        if f[0]=="path" and f[2]=="from" and f[1] in PRIMITIVE-{"bool"}:return f[1]
        if f[0]=="path" and r.wide:
            if f[1]=="U256" and f[2] in ("from_u64","from_u128","new"):return "U256"
            if f[1:]==("U512","mul_u256"):return "U512"
            if f[1]=="I256" and f[2] in ("from_i128","from_u128","from_raw_u256"):return "I256"
    if op=="unary":return hint(e[2],env,r)
    if op=="binary":
        if e[1] in COMPARISONS or e[1] in ("&&","||"):return "bool"
        return hint(e[2],env,r) or hint(e[3],env,r)
    if op=="method":
        recv,m=e[1:3]
        label=r.method_label(hint(recv,env,r),m)
        if label:return r.resolve(label)[1]
        if m=="len" and is_array(hint(recv,env,r)):return "usize"
        if m=="count_ones":return "u32"
        if m in ("unsigned_abs","lo","hi"):return "u128"
        if m=="signum":return "i128"
        if m in ("is_zero","is_negative","is_positive"):return "bool"
        if m in ("abs_u256","as_raw_u256"):return "U256"
        if m=="checked_neg":return option_type(hint(recv,env,r))
        if m=="div_rem_by_u256":return tuple_type(("U256","U256"))
        if m=="checked_div_rem_by_u256":return option_type(tuple_type(("U256","U256")))
        if m in ("checked_add","checked_sub","checked_mul"):
            t=hint(recv,env,r);return option_type(t) if t is not None else None
        if m=="ok_or" and len(e[3])==1:
            opt=hint(recv,env,r);err=hint(e[3][0],env,r)
            if is_option(opt) and isinstance(err,EnumType):return result_type_of(opt.fields[1][1],err)
        if m in ("saturating_add","saturating_sub","saturating_mul","max","min"):return hint(recv,env,r)
        if m=="try_into_u128":return option_type("u128")
        if m=="and_then" and len(e[3])==1 and e[3][0][0]=="closure":
            opt=hint(recv,env,r)
            if is_option(opt):
                scope=dict(env);scope[e[3][0][1]]=opt.fields[1][1];return hint(e[3][0][2],scope,r)
        if m in ("expect","unwrap_or") and recv[0]=="method":
            if recv[2]=="try_into_u128":return "u128"
            return hint(recv[1],env,r)
    if op=="if":
        for blk in (e[2],e[3] or []):
            scope=dict(env)
            for s in blk:
                if s[0]=="let":scope[s[1]]=r.resolve_type(s[2]) if s[2] else hint(s[3],scope,r)
                elif s[0]=="tail":
                    t=hint(s[1],scope,r)
                    if t:return t
    return None

def type_expr(e,env,expected=None,r=None):
    r=r or Resolver();op=e[0]
    te=lambda x,t=None:type_expr(x,env,t,r)
    if op=="literal":
        t=e[2] or expected;check(t in PRIMITIVE-{"bool"} or t=="usize","unresolved integer literal type");node=const(t,e[1])
    elif op=="constant":
        t=r.resolve_type(e[1]);check(t in NUM,"unsupported constant")
        check(e[2] in (("MAX","MIN") if t not in WIDE else ("MAX","MIN","ZERO","ONE","MINUS_ONE") if t=="I256" else ("MAX","ZERO","ONE")),"unsupported constant")
        node=const(t,limits(t)[1] if e[2]=="MAX" else limits(t)[0] if e[2]=="MIN" else -1 if e[2]=="MINUS_ONE" else int(e[2]=="ONE"))
    elif op=="variant":
        t=r.resolve_type(e[1]);check(isinstance(t,EnumType) and e[2] in t.variants,"unbound enum variant")
        node=const(t,t.variants.index(e[2]))
    elif op=="name":
        if e[1]=="None" and is_option(expected) and e[1] not in env:
            node=Node(expected,"none",())
        elif e[1] in env:node=Node(env[e[1]],"name",(e[1],))
        else:node=r.constant(e[1])
    elif op=="bool":node=const("bool",int(e[1]))
    elif op in ("array","repeat"):
        t=expected or hint(e,env,r);check(is_array(t),"array type unresolved")
        n=static_int(e[2],r) if op=="repeat" else len(e[1]);check(n==len(t.fields),"array length mismatch")
        xs=e[1] if op=="array" else (e[1],)*n
        check(len(xs)==len(t.fields),"array length mismatch")
        if op=="repeat":
            inner=te(e[1],t.fields[0][1]);check(inner.op=="const","array repeat currently requires a constant scalar")
        node=Node(t,"aggregate",tuple((k,te(x,ft)) for (k,ft),x in zip(t.fields,xs)))
    elif op=="index":
        a=te(e[1],hint(e[1],env,r));check(is_array(a.typ),"index requires fixed array")
        idx=te(e[2],"usize");node=Node(a.typ.fields[0][1],"index",(a,idx))
    elif op=="tuple":
        t=expected or hint(e,env,r);check(isinstance(t,Aggregate) and t.name=="tuple" and len(t.fields)==len(e[1]),"tuple type/arity mismatch")
        node=Node(t,"aggregate",tuple((k,te(x,ft)) for (k,ft),x in zip(t.fields,e[1])))
    elif op=="struct":
        t=r.resolve_type(e[1]);check(isinstance(t,Aggregate) and t.name!="tuple","unsupported record constructor")
        fields=dict(t.fields);names=[k for k,_ in e[2]]
        check(len(names)==len(set(names)) and set(names)==set(fields),"record fields mismatch")
        # Evaluate in source order, then assemble in declaration order.
        node=Node(t,"aggregate",tuple((k,te(x,fields[k])) for k,x in e[2]))
    elif op=="field":
        a=te(e[1],hint(e[1],env,r));check(isinstance(a.typ,Aggregate),"field access requires record or tuple")
        fields=dict(a.typ.fields);check(e[2] in fields,"unknown aggregate field")
        node=Node(fields[e[2]],"field",(a,e[2]))
    elif op=="call":
        path,args=e[1:]
        if path in (("name","Ok"),("name","Err")) and path[1] not in env and path[1] not in r.functions:
            check(is_result(expected) and len(args)==1,"Result constructor requires expected Result type")
            ok=path[1]=="Ok";node=Node(expected,"ok" if ok else "err",(te(args[0],expected.fields[1 if ok else 2][1]),))
        elif path==("name","Some") and "Some" not in r.functions and "Some" not in env:
            t=expected or hint(e,env,r);check(is_option(t) and len(args)==1,"unresolved Some type")
            node=Node(t,"some",(te(args[0],t.fields[1][1]),))
        elif path[0]=="name":
            name=path[1];check(name not in env,"indirect/shadowed call")
            ps,t,body=r.resolve(name);check(len(ps)==len(args),"call arity mismatch")
            node=Node(t,"call",(r.call_label(name),tuple(te(x,ft) for x,(_,ft) in zip(args,ps)),tuple(ps),body))
        elif path[1]+"::"+path[2] in r.methods:
            label=path[1]+"::"+path[2];ps,t,body=r.resolve(label)
            check(len(ps)==len(args),"associated method arity mismatch")
            node=Node(t,"call",(label,tuple(te(x,ft) for x,(_,ft) in zip(args,ps)),tuple(ps),body))
        elif path[1] in PRIMITIVE-{"bool"} and path[2]=="from":
            t=path[1];check(len(args)==1,"from arity mismatch");a=te(args[0],hint(args[0],env,r))
            check(a.typ=="bool" or (a.typ in PRIMITIVE-{"bool","i128"} and t!="i128" and WIDTH[a.typ]<=WIDTH[t]),"unbound primitive From conversion")
            node=Node(t,"cast",(a,))
        else:
            check(r.wide,"unresolved associated call")
            typ,method=path[1:]
            signatures={("U256","from_u64"):(("u64",),"U256","widen"),("U256","from_u128"):(("u128",),"U256","widen"),
                        ("I256","from_i128"):(("i128",),"I256","sign_extend"),("I256","from_u128"):(("u128",),"I256","widen"),("I256","from_raw_u256"):(("U256",),"I256","cast"),
                        ("U256","new"):(("u128","u128"),"U256","wide_new"),("U512","mul_u256"):(("U256","U256"),"U512","wide_mul")}
            check((typ,method) in signatures,"unbound wide constructor")
            ps,t,k=signatures[(typ,method)];check(len(ps)==len(args),"constructor arity mismatch")
            node=Node(t,k,tuple(te(x,ft) for x,ft in zip(args,ps)))
    elif op=="cast":
        t=r.resolve_type(e[2]);a=te(e[1],hint(e[1],env,r))
        check(a.typ in PRIMITIVE|{"usize"} and t in (PRIMITIVE-{"bool"})|{"usize"},"unsupported cast")
        node=Node(t,"cast",(a,))
    elif op=="unary":
        operator=e[1];a=te(e[2],hint(e[2],env,r) or expected)
        check(a.typ in SIGNED if operator=="-" else a.typ=="bool" or a.typ in UNSIGNED,"unsupported unary operand")
        node=Node(a.typ,"neg" if operator=="-" else "not" if a.typ=="bool" else "bitnot",(a,))
    elif op=="binary":
        symbol,left,right=e[1:]
        if symbol in ("&&","||"):operand=result="bool"
        else:
            operand=hint(left,env,r) or hint(right,env,r) or (expected if expected in NUM else None)
            check(operand in NUM or ((operand=="bool" or isinstance(operand,EnumType)) and symbol in ("==","!=")),"unresolved/unsupported operand type")
            result="bool" if symbol in COMPARISONS else operand
            if symbol not in COMPARISONS:check(operand in UNSIGNED and operand!="U512","signed or unsupported arithmetic")
        if symbol in (">>","<<"):
            check(operand in {"u64","usize"},"shift currently limited to 64-bit unsigned values")
            b=te(right,hint(right,env,r) or operand);check(b.typ in UNSIGNED and WIDTH[b.typ]<=64,"invalid shift count")
            node=Node(result,symbol,(te(left,operand),b))
        else:node=Node(result,symbol,(te(left,operand),te(right,operand)))
    elif op=="method":
        recv,m,args=e[1:];rt=hint(recv,env,r)
        label=r.method_label(rt,m)
        if label:
            ps,t,body=r.resolve(label);check(len(ps)==len(args)+1,"method arity mismatch")
            node=Node(t,"call",(label,tuple(te(x,ft) for x,(_,ft) in zip((recv,*args),ps)),tuple(ps),body))
        elif m=="len":
            check(is_array(rt) and not args,"len requires fixed array");node=const("usize",len(rt.fields))
        elif m=="count_ones":
            check(rt in {"u8","u16","u32","u64","usize","u128"} and not args,"count_ones requires primitive unsigned");node=Node("u32","popcount",(te(recv,rt),))
        elif m in ("unsigned_abs","signum"):
            check(not args,"unexpected arguments");node=Node("u128" if m=="unsigned_abs" else "i128","abs" if m=="unsigned_abs" else "signum",(te(recv,"i128"),))
        elif m in ("saturating_add","saturating_sub","saturating_mul"):
            check(rt in UNSIGNED and rt!="U512" and len(args)==1,"unsupported saturating arithmetic")
            a,b=te(recv,rt),te(args[0],rt);op2={"saturating_add":"+","saturating_sub":"-","saturating_mul":"*"}[m]
            node=Node(rt,"arith_or",(op2,a,b,const(rt,0 if op2=="-" else limits(rt)[1])))
        elif m in ("is_negative","is_positive","abs_u256","as_raw_u256","checked_neg"):
            check(r.wide and rt=="I256" and not args,"unbound signed wide accessor")
            a=te(recv,rt)
            if m in ("is_negative","is_positive"):node=Node("bool","<" if m=="is_negative" else ">",(a,const(rt,0)))
            elif m=="checked_neg":node=Node(option_type(rt),"neg_option",(a,))
            else:node=Node("U256","wide_abs" if m=="abs_u256" else "cast",(a,))
        elif m in ("is_zero","lo","hi"):
            check(r.wide and (rt=="U256" or rt=="I256" and m=="is_zero") and not args,"unbound wide accessor")
            a=te(recv,rt);node=Node("bool","==",(a,const(rt,0))) if m=="is_zero" else Node("u128",m,(a,))
        elif m in ("div_rem_by_u256","checked_div_rem_by_u256"):
            check(r.wide and rt=="U512" and len(args)==1,"unbound wide division")
            t=tuple_type(("U256","U256"));checked=m.startswith("checked")
            node=Node(option_type(t) if checked else t,"wide_divrem_option" if checked else "wide_divrem",(te(recv,"U512"),te(args[0],"U256")))
        elif m in ("checked_add","checked_sub","checked_mul"):
            check((rt in UNSIGNED and rt!="U512" or rt in SIGNED and m!="checked_mul") and len(args)==1,"unsupported checked option operand")
            symbol={"checked_add":"+","checked_sub":"-","checked_mul":"*"}[m]
            node=Node(option_type(rt),"arith_option",(symbol,te(recv,rt),te(args[0],rt)))
        elif m in ("max","min"):
            check(rt in PRIMITIVE-{"bool"} and len(args)==1,"unsupported min/max")
            node=Node(rt,m,(te(recv,rt),te(args[0],rt)))
        elif m=="try_into_u128":
            check(r.wide and rt=="U256" and not args,"unbound try_into_u128")
            node=Node(option_type("u128"),"narrow_option",(te(recv,"U256"),))
        elif m=="and_then":
            check(len(args)==1 and args[0][0]=="closure","and_then requires simple immutable closure")
            opt=te(recv,hint(recv,env,r));check(is_option(opt.typ),"and_then requires Option")
            _,name,body=args[0];check(name not in env,"closure shadowing unsupported")
            local=dict(env);local[name]=opt.typ.fields[1][1];inner=type_expr(body,local,None,r)
            check(is_option(inner.typ),"closure must return Option")
            node=Node(inner.typ,"option_then",(opt,name,inner))
        elif m=="ok_or":
            check(len(args)==1,"ok_or requires one error");a=te(recv,hint(recv,env,r));err=te(args[0],hint(args[0],env,r))
            check(is_option(a.typ) and isinstance(err.typ,EnumType),"ok_or requires Option and unit enum")
            node=Node(result_type_of(a.typ.fields[1][1],err.typ),"ok_or",(a,err))
        elif m in ("expect","unwrap_or"):
            check(recv[0]=="method","unsupported option producer")
            if recv[2]=="try_into_u128":
                check(r.wide and m=="expect" and len(args)==1 and args[0][0]=="message" and not recv[3],"unsupported narrowing")
                node=Node("u128","narrow",(te(recv[1],"U256"),))
            elif recv[2]=="checked_neg":
                check(m=="expect" and len(args)==1 and args[0][0]=="message" and not recv[3] and r.wide,"unsupported negation unwrap")
                a=te(recv[1],"I256");node=Node("I256","neg",(a,))
            else:
                check(recv[2] in ("checked_add","checked_sub","checked_mul","checked_div","checked_rem") and len(recv[3])==1,"only explicit checked integer methods supported")
                a=te(recv[1],expected or hint(recv[1],env,r));t=a.typ
                check(t in UNSIGNED and t!="U512" or t in SIGNED and recv[2] in ("checked_add","checked_sub"),"unsupported checked operand type");b=te(recv[3][0],t)
                symbol={"checked_add":"+","checked_sub":"-","checked_mul":"*","checked_div":"/","checked_rem":"%"}[recv[2]]
                if m=="expect":
                    check(len(args)==1 and args[0][0]=="message","expect requires literal message");node=Node(t,symbol,(a,b))
                else:
                    check(len(args)==1 and args[0][0] in ("constant","literal") and symbol in ("+","-","*"),"unsupported checked fallback")
                    node=Node(t,"arith_or",(symbol,a,b,te(args[0],t)))
        else:raise Unsupported(f"unsupported method {m}")
    elif op=="match":
        subject=te(e[1],hint(e[1],env,r));t=expected or hint(e,env,r)
        check(t is not None and len(e[2])>0 and len(e[2])<=32,"unresolved/oversize match")
        arms=[];seen=set();wild=False
        for pattern,x in e[2]:
            check(not wild,"arm after wildcard")
            if pattern==("wildcard",):wild=True;arms.append((None,te(x,t)));continue
            pat=te(pattern,subject.typ);check(pat.op=="const" and pat.args[0] not in seen,"duplicate/nonconstant match arm")
            seen.add(pat.args[0]);arms.append((pat,te(x,t)))
        exhaustive=wild or (isinstance(subject.typ,EnumType) and len(seen)==len(subject.typ.variants)) or (subject.typ=="bool" and len(seen)==2)
        check(exhaustive,"nonexhaustive match")
        node=Node(t,"match",(subject,tuple(arms)))
    elif op=="if":
        cond=te(e[1],"bool");check(e[3] is not None,"if expression requires else")
        t=expected or hint(e,env,r);check(t is not None,"unresolved if result type")
        node=Node(t,"if",(cond,type_block(e[2],dict(env),t,True,r),type_block(e[3],dict(env),t,True,r)))
    else:raise Unsupported(f"unsupported IR expression {op}")
    check(expected is None or node.typ==expected,f"expected {expected}, got {node.typ}")
    return node

def check_try(node,result,expression):
    check(not expression and is_variant(result) and is_variant(node.typ),"try requires Option/Result function body")
    check(is_option(node.typ)==is_option(result),"try residual type mismatch")
    if is_result(result):check(result.fields[2][1]==node.typ.fields[2][1],"Result error type mismatch")

def type_block(statements,env,result_type,expression=False,r=None,mutable=None,fallthrough=False):
    r=r or Resolver();out=[];mutable=set(mutable or ())
    # Canonical monotone while: exact zero-based counter, static upper bound,
    # final increment only; induction variable cannot be assigned in body.
    statements=list(statements)
    for j in range(len(statements)-1):
        a,b=statements[j:j+2]
        if a[0]=="mutlet" and b[0]=="while":
            name=a[1];cond=b[1];body=b[2]
            check(a[3]==("literal",0,None) and (a[2] is None or a[2]=="usize") and cond[:3]==("binary","<",("name",name)) and body and body[-1]==("assign",("name",name),"+=",("literal",1,None)),"unsupported while: requires zero-init, static bound and final += 1")
            check(a[2]=="usize" or hint(cond[3],{},r)=="usize","while induction type requires explicit usize or typed bound")
            count=static_int(cond[3],r);check(count<=16,"while bound exceeds 16")
            statements[j]=("mutlet",name,"usize",a[3])
            statements[j+1]=("counted_while",name,count,body[:-1])
    for i,s in enumerate(statements):
        k=s[0]
        if k in ("let","mutlet"):
            name,typ,e=s[1:];check(name not in env,"shadowing is not supported")
            if e[0]=="try":
                check(k=="let","mutable try binding unsupported");node=type_expr(e[1],env,None,r);check_try(node,result_type,expression)
                t=node.typ.fields[1][1]
                if typ:check(r.resolve_type(typ)==t,"try binding type mismatch")
                if name!="_":env[name]=t
                out.append(("trylet",name,node))
            else:
                node=type_expr(e,env,r.resolve_type(typ) if typ else hint(e,env,r),r)
                if name!="_":env[name]=node.typ
                if k=="mutlet":
                    check(not expression and name!="_","mutable binding in value expression unsupported");mutable.add(name)
                out.append((k,name,node))
        elif k=="assign":
            check(not expression,"assignment in value expression unsupported")
            target,operator,rhs=s[1:]
            def place(x):
                if x[0]=="name":
                    check(x[1] in mutable,"assignment requires mutable local");return x[1],env[x[1]],()
                n,t,path=place(x[1])
                if x[0]=="field":
                    check(isinstance(t,Aggregate) and x[2] in dict(t.fields),"invalid mutable field");idx=[k for k,_ in t.fields].index(x[2])
                    return n,t.fields[idx][1],path+(idx,)
                if x[0]=="index":
                    check(is_array(t),"invalid mutable array");idx=type_expr(x[2],env,"usize",r)
                    return n,t.fields[0][1],path+(idx,)
                raise Unsupported("unsupported mutable place")
            n,t,path=place(target)
            # Only plain assignment for indexed places: compound evaluation
            # order and re-borrowing are not approximated.
            if operator in ("&=","|="):
                check(t in UNSIGNED and t!="U512","bitwise assignment requires unsigned scalar")
                out.append(("assign_bits",n,path,type_expr(rhs,env,t,r),operator[0]))
            else:
                check(operator=="=" or not path,"arithmetic compound assignment only for scalar local")
                node=type_expr(rhs if operator=="=" else ("binary",operator[0],target,rhs),env,t,r)
                out.append(("assign",n,path,node))
        elif k in ("for","counted_while"):
            check(not expression,"loop in value expression unsupported")
            if k=="for":
                name,start,end,body=s[1:];lo,hi=static_int(start,r),static_int(end,r)
                check(name not in env,"loop binding shadowing unsupported")
                t=hint(start,{},r) or hint(end,{},r);check(t in UNSIGNED,"explicit unsigned induction type required")
            else:
                name,hi,body=s[1:];lo=0;t="usize"
            check(0<=lo<=hi and hi-lo<=16 and hi<=limits(t)[1],"static loop bound exceeds 16 or invalid range")
            scope=dict(env);scope[name]=t
            inner=type_block(body,scope,result_type,False,r,mutable-{name},True)
            out.append(("loop",name,t,lo,hi,inner,k=="counted_while"))
        elif k=="destructure":
            names,e=s[1:];try_mode=e[0]=="try"
            node=type_expr(e[1] if try_mode else e,env,None,r)
            if try_mode:check_try(node,result_type,expression)
            typ=node.typ.fields[1][1] if try_mode else node.typ
            check(isinstance(typ,Aggregate) and typ.name=="tuple" and len(names)==len(typ.fields),"tuple destructuring type/arity mismatch")
            for n,(_,t) in zip(names,typ.fields):
                if n!="_":check(n not in env,"shadowing is not supported");env[n]=t
            out.append(("trydestructure" if try_mode else "destructure",names,node))
        elif k=="try_stmt":
            call=s[1]
            if call[0]=="call" and any(x[0]=="borrow_mut" for x in call[2]):
                check(call[1][0]=="name","mutable borrow requires direct same-file function")
                label=call[1][1];check(label in r.functions and label not in r.imports and label not in r.methods and label not in env,"unresolved mutable callee")
                parsed=r.parse(r.functions[label]);check(len(parsed.ref_params)==1,"exactly one exclusive mutable parameter supported")
                ps,t,body=r.resolve(label,True);check(len(ps)==len(call[2]),"mutable call arity")
                borrows=[];args=[]
                for (p,pt),e in zip(ps,call[2]):
                    if p in parsed.ref_params:
                        check(e[0]=="borrow_mut" and e[1] in mutable and env[e[1]]==pt,"requires disjoint mutable local")
                        borrows.append((p,e[1]));args.append(Node(pt,"name",(e[1],)))
                    else:
                        check(e[0] in ("name","literal","constant","bool"),"mutable call additional operands must be simple values")
                        args.append(type_expr(e,env,pt,r))
                check(all(x.op!="name" or x.args[0]!=borrows[0][1] or p==borrows[0][0] for (p,_),x in zip(ps,args)),"borrow aliases another argument")
                node=Node(t,"mutcall",(label,tuple(args),tuple(ps),body,tuple(borrows)))
            else:node=type_expr(call,env,None,r)
            check_try(node,result_type,expression);out.append(("trystmt",None,node))
        elif k=="assert":out.append(("assert",type_expr(s[1],env,"bool",r)))
        elif k in ("tail","return"):
            check(i==len(statements)-1,"unreachable statement")
            check(not(expression and k=="return"),"early return inside value block unsupported")
            out.append(("result",type_expr(s[1],env,result_type,r)))
        elif k=="statement":
            check(not expression,"early return inside value block unsupported")
            e=s[1]
            if e[0]=="iflet":
                name,opt,yes=e[1:];check(name not in env and yes and yes[-1][0]=="return","if let requires unshadowed binding and final return")
                node=type_expr(opt,env,None,r);check(is_option(node.typ),"if let requires Option")
                local=dict(env);local[name]=node.typ.fields[1][1]
                out.append(("iflet_early",name,node,type_block(yes,local,result_type,False,r)))
            else:
                check(e[0]=="if","unsupported expression statement")
                if e[3] is None and len(e[2])==1 and e[2][0][0]=="return":
                    out.append(("early",type_expr(e[1],env,"bool",r),type_expr(e[2][0][1],env,result_type,r)))
                else:
                    yes=type_block(e[2],dict(env),result_type,False,r,mutable,True)
                    no=type_block(e[3] or [],dict(env),result_type,False,r,mutable,True)
                    out.append(("effect_if",type_expr(e[1],env,"bool",r),yes,no))
        else:raise Unsupported(f"unsupported typed statement {k}")
    check(fallthrough or out and out[-1][0]=="result","block must produce a value on every path")
    if fallthrough:check(not any(x[0]=="result" for x in out),"unconditional return/tail inside effect block unsupported")
    return tuple(out)

def type_function(parsed,resolver=None,allow_ref=False):
    r=resolver or Resolver()
    ps=[(n,r.resolve_type(t)) if not isinstance(t,(Aggregate,EnumType)) else (n,t) for n,t in parsed.params]
    rt=parsed.ret if isinstance(parsed.ret,Aggregate) else r.resolve_type(parsed.ret)
    def contains_option(t):return is_variant(t) or isinstance(t,Aggregate) and any(contains_option(ft) for _,ft in t.fields)
    check(not any(contains_option(t) for _,t in ps),"Option input not supported")
    check(nwords(rt)>0,"unit-only kernel return unsupported")
    check(bool(parsed.ref_params)==bool(allow_ref),"mutable reference cannot be a standalone ABI root")
    check(len(parsed.ref_params)<=1,"multiple mutable references unsupported")
    mutable=set(parsed.mutable_params)|set(parsed.ref_params)
    body=type_block(parsed.body,dict(ps),rt,r=r,mutable=mutable)
    return ps,rt,tuple(("own_param",n) for n in parsed.mutable_params)+body

def dependencies(body):
    """Transitive inlined calls and explicit wide-intrinsic operations."""
    calls=set();adapters=set()
    def walk(x,module=None):
        if isinstance(x,Node):
            if x.op in ("call","mutcall"):
                label,actual,_,inner=x.args[:4]
                scope=module
                if label.startswith("crate::"):scope=label.rsplit("::",1)[0]
                elif module:label=module+"::"+label
                calls.add(label)
                walk(actual,module);walk(inner,scope);return
            if x.op in ("wide_divrem","wide_divrem_option","narrow_option","wide_mul","wide_new","widen","narrow","lo","hi") or x.typ in WIDE:adapters.add(x.op)
            for a in x.args:walk(a,module)
        elif isinstance(x,(tuple,list)):
            for a in x:walk(a,module)
    walk(body);return sorted(calls),sorted(adapters)

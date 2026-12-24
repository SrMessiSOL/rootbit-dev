"""Small, explicitly typed intermediate representation for pure Rust math."""
from dataclasses import dataclass
from .parser import Unsupported

WIDTH={"u64":64,"u128":128,"i128":128}
NUM=set(WIDTH)
COMPARISONS={"==","!=","<",">","<=",">="}

@dataclass(frozen=True)
class Node:
    typ:str
    op:str
    args:tuple

def limits(t):
    if t=="i128":return -(1<<127),(1<<127)-1
    if t in WIDTH:return 0,(1<<WIDTH[t])-1
    if t=="bool":return 0,1
    raise Unsupported(f"unknown type {t}")

def const(t,v):
    lo,hi=limits(t)
    if not lo<=v<=hi:raise Unsupported(f"literal out of range for {t}")
    return Node(t,"const",(v,))

def check(ok,msg):
    if not ok:raise Unsupported(msg)

def hint(expr,env):
    op=expr[0]
    if op=="literal":return expr[2]
    if op=="constant":return expr[1]
    if op=="name":return env.get(expr[1])
    if op=="bool":return "bool"
    if op=="cast":return expr[2]
    if op=="unary":return "bool" if expr[1]=="!" else hint(expr[2],env)
    if op=="binary":
        if expr[1] in COMPARISONS or expr[1] in ("&&","||"):return "bool"
        return hint(expr[2],env) or hint(expr[3],env)
    if op=="method":
        if expr[2]=="unsigned_abs":return "u128"
        if expr[2] in ("expect","unwrap_or") and expr[1][0]=="method":return hint(expr[1][1],env)
    if op=="if":
        for block in (expr[2],expr[3] or []):
            e=dict(env)
            for s in block:
                if s[0]=="let":e[s[1]]=s[2] or hint(s[3],e)
                elif s[0]=="tail":
                    t=hint(s[1],e)
                    if t:return t
    return None

def type_expr(expr,env,expected=None):
    op=expr[0]
    if op=="literal":
        t=expr[2] or expected
        check(t in NUM,"unresolved integer literal type")
        node=const(t,expr[1])
    elif op=="constant":
        t=expr[1];check(t in NUM,"unsupported constant")
        node=const(t,limits(t)[1 if expr[2]=="MAX" else 0])
    elif op=="name":
        check(expr[1] in env,f"unknown variable {expr[1]}")
        node=Node(env[expr[1]],"name",(expr[1],))
    elif op=="bool":node=const("bool",int(expr[1]))
    elif op=="cast":
        target=expr[2];source=type_expr(expr[1],env,hint(expr[1],env))
        check(source.typ in NUM and target in NUM,"unsupported cast")
        node=Node(target,"cast",(source,))
    elif op=="unary":
        operator=expr[1];child=type_expr(expr[2],env,("bool" if operator=="!" else expected or hint(expr[2],env)))
        if operator=="-":check(child.typ=="i128","unary minus requires i128")
        else:check(child.typ=="bool","logical not requires bool")
        node=Node(child.typ,"neg" if operator=="-" else "not",(child,))
    elif op=="binary":
        symbol,left,right=expr[1:]
        if symbol in ("&&","||"):operand="bool";result="bool"
        else:
            operand=hint(left,env) or hint(right,env) or (expected if expected in NUM else None)
            check(operand in NUM or (operand=="bool" and symbol in ("==","!=")),"unresolved/unsupported operand type")
            result="bool" if symbol in COMPARISONS else operand
            if symbol not in COMPARISONS:check(operand in ("u64","u128"),"signed arithmetic requires explicit supported operation")
        a=type_expr(left,env,operand);b=type_expr(right,env,operand)
        check(a.typ==operand and b.typ==operand,"mixed integer widths require explicit Rust cast")
        node=Node(result,symbol,(a,b))
    elif op=="method":
        recv,method,args=expr[1:]
        if method=="unsigned_abs":
            check(not args,"unsigned_abs arguments")
            a=type_expr(recv,env,"i128");node=Node("u128","abs",(a,))
        elif method in ("expect","unwrap_or"):
            check(recv[0]=="method" and recv[2] in ("checked_add","checked_sub","checked_mul","checked_div","checked_rem") and len(recv[3])==1,
                  "only explicit checked integer methods supported")
            left=type_expr(recv[1],env,expected or hint(recv[1],env));t=left.typ;check(t in ("u64","u128"),"unsupported checked operand type")
            right=type_expr(recv[3][0],env,t);check(right.typ==t,"mixed checked operand widths")
            symbol={"checked_add":"+","checked_sub":"-","checked_mul":"*","checked_div":"/","checked_rem":"%"}[recv[2]]
            if method=="expect":
                check(len(args)==1 and args[0][0]=="message","expect requires literal message")
                node=Node(t,symbol,(left,right))
            else:
                # Eager fallback is intentionally restricted to a literal /
                # constant to preserve evaluation semantics.
                check(len(args)==1 and args[0][0] in ("constant","literal"),"unwrap_or fallback must be constant")
                check(symbol=="*","only checked_mul fallback implemented")
                fallback=type_expr(args[0],env,t)
                node=Node(t,"mul_or",(left,right,fallback))
        else:raise Unsupported(f"unsupported method {method}")
    elif op=="if":
        cond=type_expr(expr[1],env,"bool")
        check(expr[3] is not None,"if expression requires else")
        t=expected or hint(expr,env)
        check(t in WIDTH or t=="bool","unresolved if result type")
        yes=type_block(expr[2],dict(env),t,expression=True);no=type_block(expr[3],dict(env),t,expression=True)
        node=Node(t,"if",(cond,yes,no))
    else:raise Unsupported(f"unsupported IR expression {op}")
    check(expected is None or node.typ==expected,f"expected {expected}, got {node.typ}")
    return node

def type_block(statements,env,result_type,expression=False):
    out=[]
    for i,statement in enumerate(statements):
        k=statement[0]
        if k=="let":
            name,typ,e=statement[1:]
            check(name not in env,"shadowing is not supported")
            node=type_expr(e,env,typ or hint(e,env))
            env[name]=node.typ;out.append(("let",name,node))
        elif k=="assert":out.append(("assert",type_expr(statement[1],env,"bool")))
        elif k in ("tail","return"):
            check(i==len(statements)-1,"unreachable statement")
            check(not(expression and k=="return"),"early return inside value block unsupported")
            out.append(("result",type_expr(statement[1],env,result_type)))
        elif k=="statement":
            check(not expression,"early return inside value block unsupported")
            e=statement[1];check(e[0]=="if" and e[3] is None and len(e[2])==1 and e[2][0][0]=="return",
                "only if-with-early-return statements supported")
            out.append(("early",type_expr(e[1],env,"bool"),type_expr(e[2][0][1],env,result_type)))
        else:raise Unsupported(f"unsupported typed statement {k}")
    check(out and out[-1][0]=="result","block must produce a value on every path")
    return tuple(out)

def type_function(parsed):
    return parsed.params,parsed.ret,type_block(parsed.body,dict(parsed.params),parsed.ret)

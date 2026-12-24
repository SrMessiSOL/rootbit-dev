"""Static value types and canonical research wire layout (not Rust repr ABI)."""
from dataclasses import dataclass

WIDTH={"u8":8,"u16":16,"u32":32,"u64":64,"usize":64,"u128":128,"i128":128,"I256":256,"U256":256,"U512":512}
SIGNED={"i128","I256"}
PRIMITIVE={"u8","u16","u32","u64","u128","i128","bool"}

@dataclass(frozen=True)
class Aggregate:
    name:str
    fields:tuple  # (field identity, type) in declaration order

@dataclass(frozen=True)
class EnumType:
    name:str
    variants:tuple

def result_type(t,e):return Aggregate("$result",(("tag","bool"),("value",t),("error",e)))
def is_result(t):return isinstance(t,Aggregate) and t.name=="$result"
def is_variant(t):return is_option(t) or is_result(t)
def option_type(t):return Aggregate("$option",(("tag","bool"),("value",t)))
def is_option(t):return isinstance(t,Aggregate) and t.name=="$option"
def array_type(t,n):return Aggregate("$array",tuple((str(i),t) for i in range(n)))
def is_array(t):return isinstance(t,Aggregate) and t.name=="$array"
def tuple_type(types):return Aggregate("tuple",tuple((str(i),t) for i,t in enumerate(types)))
def nwords(t):
    if isinstance(t,Aggregate):return sum(nwords(x) for _,x in t.fields)
    return 1 if t=="bool" or isinstance(t,EnumType) else (WIDTH[t]+63)//64
def ndigits(t):
    return 1 if t=="bool" or isinstance(t,EnumType) else (WIDTH[t]+31)//32
def maximum(t):return (1<<WIDTH[t])-1
def limits(t):
    if isinstance(t,EnumType):return 0,len(t.variants)-1
    if t in SIGNED:return -(1<<(WIDTH[t]-1)),(1<<(WIDTH[t]-1))-1
    if t=="bool":return 0,1
    if t in WIDTH:return 0,maximum(t)
    raise ValueError(f"non-scalar type {t}")
def describe(t):
    if isinstance(t,EnumType):return {"kind":"enum","name":t.name,"variants":list(t.variants)}
    if isinstance(t,Aggregate):return {"kind":"array" if is_array(t) else "tuple" if t.name=="tuple" else "option" if is_option(t) else "result" if is_result(t) else "struct","name":t.name,"fields":[{"name":k,"type":describe(x)} for k,x in t.fields]}
    return t
def encode(t,v):
    if isinstance(t,Aggregate):
        if not isinstance(v,tuple) or len(v)!=len(t.fields):raise ValueError("invalid aggregate")
        return [w for (_,x),y in zip(t.fields,v) for w in encode(x,y)]
    return [(v>>(64*i))&((1<<64)-1) for i in range(nwords(t))]
def validate(t,v):
    if isinstance(t,Aggregate):
        return isinstance(v,tuple) and len(v)==len(t.fields) and all(validate(x,y) for (_,x),y in zip(t.fields,v)) and (not is_variant(t) or v[0] or v[1]==zero(t.fields[1][1])) and (not is_result(t) or not v[0] or v[2]==zero(t.fields[2][1]))
    lo,hi=limits(t);return type(v) is int and lo<=v<=hi
def zero(t):
    return tuple(zero(x) for _,x in t.fields) if isinstance(t,Aggregate) else 0

"""Typed IR integer interpreter and an independent, pinned Percolator oracle."""
import itertools
import random
from dataclasses import dataclass
@dataclass
class Cell:
    value:object
FALL=object()
from .types import WIDTH,SIGNED,limits,Aggregate,EnumType,validate,zero,is_option,is_result

class NoneReturned(Exception):pass
class ErrReturned(Exception):
    def __init__(self,error):self.error=error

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
    return v-(1<<w) if t in SIGNED and v>>(w-1) else v

def evaluate(node,env):
    op=node.op;args=node.args;t=node.typ
    if op=="const":return args[0]
    if op=="name":
        v=env[args[0]];return v.value if isinstance(v,Cell) else v
    if op=="none":return zero(t)
    if op=="some":return (1,evaluate(args[0],env))
    if op=="ok":return (1,evaluate(args[0],env),zero(t.fields[2][1]))
    if op=="err":return (0,zero(t.fields[1][1]),evaluate(args[0],env))
    if op=="option_then":
        tag,v=evaluate(args[0],env)
        if not tag:return zero(t)
        scope=dict(env);scope[args[1]]=v;return evaluate(args[2],scope)
    if op=="narrow_option":
        v=evaluate(args[0],env);return (1,v) if v<(1<<128) else (0,0)
    if op in ("min","max"):
        a,b=(evaluate(x,env) for x in args);return min(a,b) if op=="min" else max(a,b)
    if op=="ok_or":
        tag,v=evaluate(args[0],env);err=evaluate(args[1],env)
        return (1,v,zero(t.fields[2][1])) if tag else (0,zero(t.fields[1][1]),err)
    if op=="match":
        v=evaluate(args[0],env)
        for pat,e in args[1]:
            if pat is None or evaluate(pat,env)==v:return evaluate(e,env)
        raise ValueError("unmatched enum/integer value")
    if op=="if":return block(args[1] if evaluate(args[0],env) else args[2],dict(env))
    if op=="aggregate":
        fields={k:evaluate(x,env) for k,x in args};return tuple(fields[k] for k,_ in t.fields)
    if op=="index":
        a,idx=(evaluate(x,env) for x in args)
        if not 0<=idx<len(a):raise Rejected(204)
        return a[idx]
    if op=="field":
        a=evaluate(args[0],env);return a[[k for k,_ in args[0].typ.fields].index(args[1])]
    if op in ("call","mutcall"):
        _,actual,params,body=args[:4];refs=dict(args[4]) if op=="mutcall" else {}
        local={n:env[refs[n]] if n in refs else evaluate(x,env) for (n,_),x in zip(params,actual)}
        try:return block(body,local)
        except NoneReturned:return zero(t)
        except ErrReturned as e:return (0,zero(t.fields[1][1]),e.error)
    if op=="arith_option":
        symbol,x,y=args;a,b=(evaluate(e,env) for e in (x,y));v={"+":lambda:a+b,"-":lambda:a-b,"*":lambda:a*b}[symbol]()
        return (1,v) if validate(t.fields[1][1],v) else zero(t)
    if op=="arith_or":
        symbol,x,y,f=args;a,b,fb=(evaluate(e,env) for e in (x,y,f));v={"+":lambda:a+b,"-":lambda:a-b,"*":lambda:a*b}[symbol]()
        return v if validate(t,v) else fb
    if op=="wide_new":return evaluate(args[0],env)+(evaluate(args[1],env)<<128)
    if op=="wide_mul":return evaluate(args[0],env)*evaluate(args[1],env)
    if op in ("wide_divrem","wide_divrem_option"):
        a,b=(evaluate(x,env) for x in args)
        if not b:raise Rejected(200 if op=="wide_divrem_option" else 100)
        q,rem=divmod(a,b)
        if op=="wide_divrem_option":return (1,(q,rem)) if q<(1<<256) else zero(t)
        if q>=(1<<256):raise Rejected(201)
        return q,rem
    a=evaluate(args[0],env)
    if op in ("widen","sign_extend"):return a
    if op=="bitnot":return cast(~a,t)
    if op=="popcount":return a.bit_count()
    if op=="neg_option":return (1,-a) if validate(t.fields[1][1],-a) else zero(t)
    if op=="wide_abs":
        if a==-(1<<255):raise Rejected(200)
        return abs(a)
    if op=="narrow":return checked(a,t)
    if op=="lo":return a&((1<<128)-1)
    if op=="hi":return a>>128
    if op=="signum":return (a>0)-(a<0)
    if op=="cast":return cast(a,t)
    if op=="neg":return checked(-a,t)
    if op=="abs":return abs(a)
    if op=="not":return int(not a)
    if op=="&&":return int(bool(a) and bool(evaluate(args[1],env)))
    if op=="||":return int(bool(a) or bool(evaluate(args[1],env)))
    b=evaluate(args[1],env)
    if op in ("&","|","^"):return {"&":a&b,"|":a|b,"^":a^b}[op]
    if op in (">>","<<"):
        if b>=64:raise Rejected(204)
        return cast(a<<b if op=="<<" else a>>b,t)
    if op=="+":return checked(a+b,t)
    if op=="-":return checked(a-b,t,201 if t in SIGNED else 202)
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

def block(stmts,env,fallthrough=False):
    for s in stmts:
        if s[0] in ("let","mutlet"):
            v=evaluate(s[2],env)
            if s[1]!="_":env[s[1]]=Cell(v) if s[0]=="mutlet" else v
        elif s[0]=="own_param":env[s[1]]=Cell(env[s[1]])
        elif s[0] in ("assign","assign_bits"):
            _,n,path,node=s[:4];rhs=evaluate(node,env)
            def update(value,path):
                if not path:return (value&rhs if s[4]=="&" else value|rhs) if s[0]=="assign_bits" else rhs
                k,*rest=path;idx=k if isinstance(k,int) else evaluate(k,env)
                if not 0<=idx<len(value):raise Rejected(204)
                return value[:idx]+(update(value[idx],rest),)+value[idx+1:]
            env[n].value=update(env[n].value,path)
        elif s[0]=="loop":
            _,name,t,lo,hi,inner,while_mode=s
            for j in range(lo,hi):
                scope=dict(env);scope[name]=j;v=block(inner,scope,True)
                if v is not FALL:return v
            if while_mode:env[name].value=hi
        elif s[0]=="effect_if":
            v=block(s[2] if evaluate(s[1],env) else s[3],dict(env),True)
            if v is not FALL:return v
        elif s[0]=="destructure":
            v=evaluate(s[2],env)
            for n,a in zip(s[1],v):
                if n!="_":env[n]=a
        elif s[0] in ("trylet","trydestructure","trystmt"):
            result=evaluate(s[2],env);tag,v=result[:2]
            if not tag:
                if len(result)==3:raise ErrReturned(result[2])
                raise NoneReturned()
            if s[0]=="trylet":
                if s[1]!="_":env[s[1]]=v
            elif s[0]=="trydestructure":
                for n,a in zip(s[1],v):
                    if n!="_":env[n]=a
        elif s[0]=="assert":
            if not evaluate(s[1],env):raise Rejected(200)
        elif s[0]=="result":return evaluate(s[1],env)
        elif s[0]=="iflet_early":
            tag,v=evaluate(s[2],env)
            if tag:
                local=dict(env);local[s[1]]=v;return block(s[3],local)
        elif s[0]=="early":
            if evaluate(s[1],env):return evaluate(s[2],env)
    if fallthrough:return FALL
    raise ValueError("missing return path")

def run(params,ret,stmts,args):
    if len(params)!=len(args):raise ValueError("incorrect argument count")
    env={}
    for (name,t),v in zip(params,args):
        if not validate(t,v):raise ValueError("invalid typed input")
        env[name]=v
    try:
        v=block(stmts,env)
        if not validate(ret,v):raise ValueError("invalid typed output")
        return 0,v
    except NoneReturned:return 0,zero(ret)
    except ErrReturned as e:return 0,(0,zero(ret.fields[1][1]),e.error)
    except Rejected as e:return e.status,zero(ret)

U=(1<<128)-1
I=(1<<127)-1
U256=(1<<256)-1
CODEC_COUNTS={"bool":2,"side":2,"side_mode":3,"asset_lifecycle":6,"market_mode":3,"backing_bucket_status":4,"recovery_reason":8}
V16_NAMES={"active_bitmap_with_cleared","liquidation_remaining_active_bitmap_after_close","uncovered_loss_remains_with_open_risk","unattributed_loss_lock_after_pnl","add_non_min_i128","margin_requirement","active_bitmap_is_empty","active_bitmap_get","active_bitmap_count_ones","backing_domain_fee_split_for_lien_delta_num","apply_backing_utilization_fee_charge","liquidation_risk_notional_ceil","risk_notional_ceil","trade_notional_floor","trade_fee_notional_ceil","checked_fee_bps","liquidation_fee_for_close","liquidation_fee_from_raw_fee","validate_basis_or_zero","validate_basis","social_loss_book_split","loss_weight_for_basis","v16_domain_count_for_market_slots","v16_domain_pair_for_asset_index","trade_preflight_risk_gate","asset_risk_increase_gate","adjust_u128","signed_position","opposite_side","fraction_ge","validate_non_min_i128","validate_fee_credits"} | {f"{direction}_{kind}" for direction in ("encode","decode") for kind in CODEC_COUNTS}
PERCO_NAMES=V16_NAMES|{"floor_div_signed_conservative","wide_signed_mul_div_floor","wide_signed_mul_div_floor_from_k_pair","checked_mul_div_ceil_u256","div_rem_u256","ceil_div_positive_checked","mul_div_floor_u256","mul_div_floor_u256_with_rem","mul_div_ceil_u256","saturating_mul_u256_u64","wide_mul_div_floor_u128","encode_bool","liquidation_uncovered_loss_after_principal","same_side_risk_reduction_or_flat_obligation","pending_domain_loss_barrier_blocks_position_change","mul_div_floor_u128","mul_div_ceil_u128","floor_div_signed_conservative_i128","fee_debt_u128_checked","saturating_mul_u128_u64","trade_account_requires_initial_margin"}

def percolator_math(name,args):
    # Independent mathematical contracts: no evaluation of generated IR
    # and no Rust toolchain required. Exact pinned Rust is a separate gate.
    # V16Result values are returned as tagged data, not runtime rejections.
    if name=="active_bitmap_is_empty":return 0,int(args[0][0]==0)
    if name=="active_bitmap_get":return 0,int(args[1]<16 and bool(args[0][0]&(1<<args[1])))
    if name=="active_bitmap_count_ones":return 0,args[0][0].bit_count()
    if name in ("active_bitmap_with_cleared","liquidation_remaining_active_bitmap_after_close"):
        bitmap,index=args[:2]
        if name=="liquidation_remaining_active_bitmap_after_close" and args[2]!=args[3]:return 0,(1,bitmap,0)
        if index>=16:return 0,(0,(0,),0)
        return 0,(1,(bitmap[0]&~(1<<index),),0)
    if name=="uncovered_loss_remains_with_open_risk":
        pnl,capital,bitmap=args
        return 0,int(pnl<0 and -pnl>capital and bitmap[0]!=0)
    if name=="unattributed_loss_lock_after_pnl":
        locked,bitmap,pnl=args
        return 0,int(pnl<0 and (locked or bitmap[0].bit_count()>1))
    if name=="add_non_min_i128":
        q=sum(args)
        return 0,(1,q,0) if -I<=q<=I else (0,0,1)
    def ok(v):return 0,(1,v,0)
    def err(v,e):return 0,(0,v,e)
    def ceil(n,d):return (n+d-1)//d
    def fit(v):return ok(v) if 0<=v<=U else err(0,1)
    if name=="margin_requirement":
        n,b,f=args
        return fit(max(ceil(n*b,10000),f)) if n else ok(0)
    if name=="backing_domain_fee_split_for_lien_delta_num":
        n,fee,ins=args;z=(0,0,0,0)
        if fee>10000 or ins>10000 or n%10**12:return err(z,0)
        atoms=n//10**12;total=ceil(atoms*fee,10000);insurance=total*ins//10000
        return ok((atoms,total,total-insurance,insurance))
    if name=="apply_backing_utilization_fee_charge":
        ac,tot,bucket,pnl,req=args;z=(0,0,0,0);charge=min(ac,req) if pnl>=0 else 0
        if not charge:return ok((0,ac,tot,bucket))
        if charge>tot:return err(z,11)
        if bucket+charge>U:return err(z,10)
        return ok((charge,ac-charge,tot-charge,bucket+charge))
    if name in ("liquidation_risk_notional_ceil","risk_notional_ceil","trade_notional_floor","trade_fee_notional_ceil","checked_fee_bps"):
        a,b=args
        if name=="liquidation_risk_notional_ceil" and a and (a>10**14 or b>10**12):return err(0,0)
        den=10000 if name=="checked_fee_bps" else 10**6
        return fit(a*b//den if name=="trade_notional_floor" else ceil(a*b,den))
    if name in ("liquidation_fee_for_close","liquidation_fee_from_raw_fee"):
        if name=="liquidation_fee_for_close":
            n,b,m,cap,full=args
            if n>10**20 or b>10000:return err(0,0)
            raw=ceil(n*b,10000)
        else:raw,m,cap,full=args
        if not full and m and raw<m:return err(0,8)
        return ok(min(max(raw,m),cap))
    if name in ("validate_basis","validate_basis_or_zero"):
        a=args[0];return ok(()) if (a!=0 and abs(a)<=10**14) or (a==0 and name.endswith("or_zero")) else err((),4)
    if name=="social_loss_book_split":
        chunk,rem,w=args;z=(0,0)
        if not w:return err(z,0)
        n=chunk*10**21+rem
        return err(z,1) if n>U else ok(divmod(n,w))
    if name=="loss_weight_for_basis":
        a,b=args
        return fit(ceil(a*10**15,b)) if b else err(0,4)

    if name.startswith("encode_") and name[7:] in CODEC_COUNTS:return 0,args[0]
    if name.startswith("decode_") and name[7:] in CODEC_COUNTS:
        return 0,(1,args[0],0) if args[0]<CODEC_COUNTS[name[7:]] else (0,0,0)
    if name=="v16_domain_count_for_market_slots":return 0,(1,2*args[0],0)
    if name=="v16_domain_pair_for_asset_index":
        x=args[0];return 0,(1,(2*x,2*x+1),0) if x<(1<<63) else (0,(0,0),1)
    if name=="trade_preflight_risk_gate":
        increase,stale,lag,barrier=args;return 0,(0,(),7) if barrier or increase and (stale or lag) else (1,(),0)
    if name=="asset_risk_increase_gate":return 0,(1,(),0) if args==(2,0,0) else (0,(),7)
    if name=="adjust_u128":
        current,old,new=args;v=current+new-old
        return 0,(1,v,0) if 0<=v<=U else (0,0,1 if v>U else 11)
    if name=="signed_position":
        active,_,_,side,basis,*_=args[0]
        if not active:return 0,0
        mag=abs(basis)
        if mag==(1<<127):return (201,0) if side else (0,-mag)
        return 0,-mag if side else mag
    if name=="opposite_side":return 0,1-args[0]
    if name=="fraction_ge":
        a,b,c,d=args
        return 0,(0,0,0) if b==0 or d==0 else (1,int(a*d>=c*b),0)
    if name=="validate_non_min_i128":return 0,(0,(),1) if args[0]==-(1<<127) else (1,(),0)
    if name=="validate_fee_credits":
        x=args[0];return 0,(0,(),1) if x==-(1<<127) else (0,(),4) if x>0 else (1,(),0)
    if name=="checked_mul_div_ceil_u256":
        a,b,d=args
        if not d:return 0,(0,0)
        q=(a*b+d-1)//d
        return (0,(1,q)) if q<=U256 else (0,(0,0))
    if name=="div_rem_u256":
        n,d=args
        return (0,divmod(n,d)) if d else (100,(0,0))
    if name=="ceil_div_positive_checked":
        n,d=args
        return (0,(n+d-1)//d) if d else (200,0)
    if name in ("mul_div_floor_u256","mul_div_floor_u256_with_rem","mul_div_ceil_u256","wide_mul_div_floor_u128"):
        a,b,d=args;paired=name=="mul_div_floor_u256_with_rem";z=(0,0) if paired else 0
        if not d:return 200,z
        q,r=divmod(a*b,d)
        if name=="mul_div_ceil_u256" and r:q+=1
        if q>(U if name=="wide_mul_div_floor_u128" else U256):return 201,z
        return 0,(q,r) if paired else q
    if name=="saturating_mul_u256_u64":return 0,min(U256,args[0]*args[1])
    if name=="encode_bool":return 0,args[0]
    if name=="liquidation_uncovered_loss_after_principal":return 0,max(0,-args[0]-args[1])
    if name in ("same_side_risk_reduction_or_flat_obligation","pending_domain_loss_barrier_blocks_position_change"):
        current,next=args[-2:]
        reduction=current!=0 and (next==0 or (current>0)==(next>0)) and abs(next)<abs(current)
        return 0,int(reduction if len(args)==2 else bool(args[0]) and not reduction)
    if name in ("mul_div_floor_u128","mul_div_ceil_u128"):
        a,b,d=args
        if d==0:return 200,0
        p=a*b
        if p>U:return 201,0
        q,r=divmod(p,d)
        return 0,q+(name.endswith("ceil_u128") and r!=0)
    if name=="floor_div_signed_conservative":
        n,d=args
        if not d:return 200,0
        q=n//d
        # Pinned Rust rejects MIN when it tries to negate the raw quotient.
        return (201,0) if q==-(1<<255) else (0,q)
    if name=="wide_signed_mul_div_floor":
        a,k,d=args
        if not d:return 200,0
        if not a or not k:return 0,0
        if k==-(1<<255):return 200,0
        q,r=divmod(a*abs(k),d)
        if q>U256:return 201,0
        if k>=0:return 0,cast(q,"I256")
        q+=bool(r)
        if q>U256 or q==1<<255:return 201,0
        return 0,-cast(q,"I256")
    if name=="wide_signed_mul_div_floor_from_k_pair":
        a,kt,kn,d=args
        if not d:return 200,0
        q=a*(kn-kt)//d
        if abs(q)>U:return 201,0
        if abs(q)>I:return 200,0
        return 0,q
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
    if isinstance(t,Aggregate):
        es=[edges(x) for _,x in t.fields]
        return [tuple(e[i%len(e)] for e in es) for i in range(max(map(len,es),default=1))]
    if isinstance(t,EnumType):return list(range(len(t.variants)))
    if t=="bool":return [0,1]
    if t=="u8":return list(range(256))
    lo,hi=limits(t)
    if t in SIGNED:return [lo,lo+1,-(1<<128) if t=="I256" else -(1<<64),-1,0,1,1<<64,hi-1,hi]
    return list(dict.fromkeys(v for v in [0,1,2,(1<<32)-1,1<<32,(1<<64)-1,1<<64,*([(1<<128)-1,1<<128,(1<<192)-1,1<<192] if t in ("U256","U512") else []),hi-1,hi] if lo<=v<=hi))
def filled(t,v):
    return tuple(filled(x,v) for _,x in t.fields) if isinstance(t,Aggregate) else min(v,len(t.variants)-1) if isinstance(t,EnumType) else v
def random_value(t,i,rng):
    if isinstance(t,Aggregate):return tuple(random_value(x,i,rng) for _,x in t.fields)
    if isinstance(t,EnumType):return rng.randrange(len(t.variants))
    lo,hi=limits(t)
    if t=="bool":return rng.randrange(2)
    if i%3==0:return rng.randrange(max(lo,-(1<<64)+1 if t in SIGNED else 0),min(hi,(1<<64)-1)+1)
    if i%3==1:return rng.randrange(lo,hi+1)
    return rng.choice(edges(t))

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
                row=[filled(t,1) for t in types];row[i]=e;rows.append(tuple(row))
            for e in all_edges[i]:
                row=[filled(t,0) for t in types];row[i]=e;rows.append(tuple(row))
        for _ in range(30):rows.append(tuple(rng.choice(e) for e in all_edges))
    for i in range(samples):
        rows.append(tuple(random_value(t,i,rng) for t in types))
    return list(dict.fromkeys(rows))


def percolator_cases(name):
    """Supplement full-width/fuzz vectors with domain-scale accepted cases."""
    if name=="active_bitmap_with_cleared":return [((word,),i) for word in (0,1,0x8000,0xffff,(1<<64)-1) for i in range(18)]
    if name=="liquidation_remaining_active_bitmap_after_close":return [((0xffff,),i,a,b) for i in range(18) for a,b in ((0,0),(1,1),(1,2),(2,1))]
    if name=="active_bitmap_get":return [((word,),i) for word in (0,1,0x8000,0xffff,1<<63,U & ((1<<64)-1)) for i in range(18)]
    if name=="backing_domain_fee_split_for_lien_delta_num":return [(a*10**12,f,i) for a in (0,1,100,10**15) for f in (0,25,10000) for i in (0,5000,10000)]
    if name=="apply_backing_utilization_fee_charge":return [(100,80,20,5,30),(100,10,20,5,30),(100,80,U,5,30),(100,80,20,-1,30)]
    if name in ("risk_notional_ceil","liquidation_risk_notional_ceil","trade_notional_floor","trade_fee_notional_ceil"):return [(1,1),(10**6,10**6),(10**14,10**12),(10**14+1,1),(1,10**12+1),(U,2)]
    if name=="checked_fee_bps":return [(1,1),(10**6,25),(U,10000),(U,10001)]
    if name=="liquidation_fee_for_close":return [(10**6,100,200,100000,0),(10**6,100,200,100000,1),(10**20,10000,0,U,1),(10**20+1,10000,0,U,1)]
    if name=="liquidation_fee_from_raw_fee":return [(1,10,100,0),(1,10,100,1),(11,10,5,0)]
    if name.startswith("validate_basis"):return [(v,) for v in (0,1,-1,10**14,-10**14,10**14+1,-10**14-1)]
    if name=="social_loss_book_split":return [(1,0,10**15),(123,42,101),(U//10**21,9,1),(U//10**21+1,0,1)]
    if name=="loss_weight_for_basis":return [(1,10**15),(10**14,10**15),(0,0),(U,1)]
    if name=="signed_position":
        return [( (a,0,0,s,b,0,0,0,0,0,0,0,0,0,0,0), ) for a in (0,1) for s in (0,1) for b in (-(1<<127),-10,0,10,(1<<127)-1)]
    return []

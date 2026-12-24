"""Conservative lexical inventory and a deliberately small typed Rust parser.

No macro expansion, compilation, imports, or execution of input source here.
Unrecognized grammar must produce a diagnostic, never a guessed translation.
"""
from dataclasses import dataclass
import re

from .types import PRIMITIVE
TYPES=PRIMITIVE
RAW=re.compile(r'(?:br|r)(#+)?"')
CHAR=re.compile(r"(?:b)?'(?:\\.|[^'\n\\])'")
LIFETIME=re.compile(r"'[A-Za-z_][A-Za-z_0-9]*")
INTEGER=re.compile(r"(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|0[oO][0-7_]+|[0-9][0-9_]*)(?:[iu](?:8|16|32|64|128|size))?")
IDENT=re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
class Unsupported(ValueError):pass

@dataclass(frozen=True)
class Token:
    text:str
    line:int
    start:int
    end:int

def lex(source):
    out=[];i=0;line=1;n=len(source)
    multi=("::","->","=>","==","!=","<=",">=","&&","||","<<",">>","+=","-=","*=","/=","&=","|=","..=","..")
    while i<n:
        if source[i].isspace():
            if source[i]=="\n":line+=1
            i+=1;continue
        start=i;startline=line
        if source.startswith("//",i):
            j=source.find("\n",i);i=n if j<0 else j;continue
        if source.startswith("/*",i):
            depth=1;i+=2
            while depth and i<n:
                if source.startswith("/*",i):depth+=1;i+=2
                elif source.startswith("*/",i):depth-=1;i+=2
                else:
                    if source[i]=="\n":line+=1
                    i+=1
            if depth:raise Unsupported(f"line {startline}: unterminated block comment")
            continue
        # Rust raw and ordinary strings, including byte strings; recognized
        # atomically for inventory only. Never evaluate literal text.
        raw=RAW.match(source,i)
        if raw:
            end='"'+(raw.group(1) or "");j=source.find(end,i+len(raw.group(0)))
            if j<0:raise Unsupported(f"line {startline}: unterminated raw string")
            i=j+len(end);line+=source[start:i].count("\n")
        elif source[i]=='"' or source.startswith('b"',i):
            if source[i]=='b':i+=1
            i+=1
            while i<n:
                if source[i]=='\\':i+=2;continue
                if source[i]=='"':i+=1;break
                if source[i]=="\n":line+=1
                i+=1
            else:raise Unsupported(f"line {startline}: unterminated string")
        elif source[i]=="'" or source.startswith("b'",i):
            # Distinguish common single-character literals from lifetimes.
            m=CHAR.match(source,i)
            if m:i+=len(m.group(0))
            else:
                m=LIFETIME.match(source,i)
                i+=len(m.group(0)) if m else 1
        else:
            m=INTEGER.match(source,i)
            if m:i+=len(m.group(0))
            else:
                m=IDENT.match(source,i)
                if m:i+=len(m.group(0))
                else:
                    op=next((x for x in multi if source.startswith(x,i)),None)
                    i+=len(op) if op else 1
        out.append(Token(source[start:i],startline,start,i))
    return out

@dataclass
class Function:
    name:str
    line:int
    head:list
    body:list
    attributes:list
    start:int
    end:int

def balanced(tokens,i,left,right):
    if i>=len(tokens) or tokens[i].text!=left:raise Unsupported(f"expected {left}")
    depth=1
    for j in range(i+1,len(tokens)):
        if tokens[j].text==left:depth+=1
        elif tokens[j].text==right:
            depth-=1
            if depth==0:return j
    raise Unsupported(f"line {tokens[i].line}: unclosed {left}")

def inventory(source):
    """Collect top-level free fn items, not methods or nested/test items."""
    ts=lex(source);i=0;depth=0;items=[];attrs=[];other=0;unclassified=0
    while i<len(ts):
        t=ts[i].text
        if t=="#" and depth==0 and i+1<len(ts) and ts[i+1].text=="[":
            j=balanced(ts,i+1,"[","]");attrs.append(" ".join(x.text for x in ts[i+2:j]));i=j+1;continue
        if t=="{" :
            if depth==0:unclassified+=1
            depth+=1;attrs=[] if depth==1 else attrs
        elif t=="}":
            depth-=1
            if depth<0:raise Unsupported(f"line {ts[i].line}: unexpected closing brace")
        elif t=="fn":
            if depth:other+=1
            else:
                if i+1>=len(ts):raise Unsupported("missing fn name")
                name=ts[i+1].text;j=i+2;p=0;q=0
                while j<len(ts):
                    v=ts[j].text
                    if v=="(":p+=1
                    elif v==")":p-=1
                    elif v=="[":q+=1
                    elif v=="]":q-=1
                    elif v in ("{",";") and p==0 and q==0:break
                    j+=1
                if j==len(ts):raise Unsupported(f"line {ts[i].line}: incomplete fn item")
                if ts[j].text==";":other+=1;i=j+1;attrs=[];continue
                end=balanced(ts,j,"{","}")
                # Qualifiers immediately before fn are a hard gate for unsafe,
                # extern and async. Visibility and const are not meaningful
                # in the generated mathematical test ABI.
                k=i-1
                while k>=0 and ts[k].text in ("pub","const","async","unsafe","extern"):
                    k-=1
                quals=[v.text for v in ts[k+1:i]]
                if k>=0 and ts[k].text not in ("]","}",";"):quals.append("unsupported item prefix")
                # A function-pointer type / other top-level non-item must
                # not be translated as though it were a function definition.
                if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*",name):
                    other+=1;i+=1;continue
                items.append(Function(name,ts[i].line,ts[i+2:j],ts[j+1:end],attrs+quals,
                                      ts[i].start,ts[end].end));attrs=[];i=end+1;continue
        elif depth==0 and t==";":attrs=[]
        if depth==0 and t not in ("pub","const",";","}"):unclassified+=1
        i+=1
    if depth:raise Unsupported("unbalanced braces")
    return items,other,unclassified

@dataclass
class Parsed:
    name:str
    params:list
    ret:str
    body:list
    mutable_params:tuple=()
    ref_params:tuple=()

class Parser:
    def __init__(self,tokens,types=()):
        self.ts=tokens;self.i=0;self.types=set(types)
    def peek(self):return self.ts[self.i].text if self.i<len(self.ts) else "<eof>"
    def pop(self):
        if self.i>=len(self.ts):raise Unsupported("unexpected end")
        t=self.ts[self.i];self.i+=1;return t.text
    def eat(self,v):
        if self.peek()==v:self.pop();return True
        return False
    def need(self,v):
        got=self.pop()
        if got!=v:raise Unsupported(f"expected {v}, got {got}")
    def name(self):
        x=self.pop()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*",x) or x in TYPES:raise Unsupported(f"unsupported identifier {x}")
        return x
    def typ(self):
        t=self.pop()
        if t in ("Result","V16Result"):
            if t=="V16Result" and t not in self.types:raise Unsupported("unbound result alias")
            self.need("<");ok=self.typ()
            if t=="Result":self.need(",");err=self.typ()
            else:err="V16Error"
            self.need(">");return ("result",ok,err)
        if t=="Option":
            self.need("<");value=self.typ();self.need(">");return ("option",value)
        if t=="[":
            element=self.typ();self.need(";");length=self.expr();self.need("]");return ("array",element,length)
        if t=="(":
            if self.eat(")"):return ("tuple",())
            fields=[self.typ()];self.need(",")
            while self.peek()!=")":
                fields.append(self.typ())
                if not self.eat(","):break
            self.need(")")
            return ("tuple",tuple(fields))
        if t not in TYPES and t not in self.types:raise Unsupported(f"unsupported type {t}")
        return t
    def eof(self):
        if self.peek()!="<eof>":raise Unsupported(f"trailing syntax {self.peek()}")
    def signature(self):
        self.need("(");params=[];self.mutable_params=[];self.ref_params=[]
        if self.peek()!=")":
            while True:
                mut=self.eat("mut");name=self.name();self.need(":");ref=self.eat("&")
                if ref:self.need("mut")
                t=self.typ()
                if mut and ref:raise Unsupported("mutable reference binding unsupported")
                if mut:self.mutable_params.append(name)
                if ref:self.ref_params.append(name)
                if any(k==name for k,_ in params):raise Unsupported("duplicate parameter")
                params.append((name,t))
                if not self.eat(",") or self.peek()==")":break
        self.need(")");self.need("->");ret=self.typ();self.eof()
        if not params:raise Unsupported("parameterless functions not yet supported")
        return params,ret
    def statements(self,closing="<eof>"):
        stm=[]
        while self.peek()!=closing:
            tok=self.peek()
            if tok=="<eof>":raise Unsupported("unterminated block")
            if tok=="let":
                self.pop()
                if self.eat("("):
                    names=[self.name()];self.need(",")
                    while self.peek()!=")":
                        names.append(self.name())
                        if not self.eat(","):break
                    self.need(")");self.need("=");e=self.expr();self.need(";");stm.append(("destructure",tuple(names),e))
                else:
                    mut=self.eat("mut");name=self.name();typ=self.typ() if self.eat(":") else None
                    self.need("=");e=self.expr();self.need(";");stm.append(("mutlet" if mut else "let",name,typ,e))
            elif tok=="for":
                self.pop();name=self.name();self.need("in");start=self.expr();self.need("..");end=self.expr();stm.append(("for",name,start,end,self.block()))
            elif tok=="while":
                self.pop();cond=self.expr();stm.append(("while",cond,self.block()))
            elif tok=="assert":
                self.pop();self.need("!");self.need("(");e=self.expr()
                if self.eat(","):
                    msg=self.pop()
                    if not (msg.startswith('"') and msg.endswith('"')):raise Unsupported("assert message must be a string")
                    self.eat(",")
                self.need(")");self.need(";");stm.append(("assert",e))
            elif tok=="return":
                self.pop();e=self.expr();self.need(";");stm.append(("return",e))
                if self.peek()!=closing:raise Unsupported("unreachable statements after unconditional return")
            else:
                e=self.expr()
                if self.peek() in ("=","+=","-=","*=","&=","|="):
                    operator=self.pop();rhs=self.expr();self.need(";")
                    stm.append(("assign",e,operator,rhs))
                elif self.eat(";"):
                    if e[0]=="try":stm.append(("try_stmt",e[1]))
                    elif e[0] in ("if","iflet"):stm.append(("statement",e))
                    else:raise Unsupported("unsupported expression statement")
                elif self.peek()==closing:
                    stm.append(("tail",e))
                elif e[0] in ("if","iflet"):
                    stm.append(("statement",e))
                else:raise Unsupported(f"expected semicolon or block end, got {self.peek()}")
        return stm
    def block(self):
        self.need("{");stm=self.statements("}");self.need("}");return stm
    # Rust precedence for the supported subset. Shifts and bitwise operators
    # intentionally excluded rather than silently lowered.
    PREC={"||":1,"&&":2,"==":3,"!=":3,"<":3,">":3,"<=":3,">=":3,
          "|":4,"^":5,"&":6,"<<":7,">>":7,"+":8,"-":8,"*":9,"/":9,"%":9}
    def arguments(self):
        self.need("(");args=[]
        while self.peek()!=")":
            if self.peek().startswith('"'):args.append(("message",self.pop()))
            elif self.eat("|"):
                name=self.name();self.need("|");args.append(("closure",name,self.expr()))
            else:args.append(self.expr())
            if not self.eat(","):break
        self.need(")")
        return tuple(args)
    def expr(self,minimum=0):
        t=self.pop()
        if t=="match":
            value=self.expr();self.need("{");arms=[]
            while self.peek()!="}":
                k=self.pop()
                if k=="_":pattern=("wildcard",)
                elif k in ("true","false"):pattern=("bool",k=="true")
                elif re.fullmatch(r"[0-9]+",k):pattern=("literal",int(k),None)
                elif self.eat("::"):pattern=("variant",k,self.pop())
                else:raise Unsupported("unsupported match pattern")
                self.need("=>");arms.append((pattern,self.expr()))
                if not self.eat(","):break
            self.need("}");v=("match",value,tuple(arms))
        elif t=="if":
            if self.eat("let"):
                self.need("Some");self.need("(");name=self.name();self.need(")");self.need("=")
                option=self.expr();yes=self.block();v=("iflet",name,option,yes)
            else:
                cond=self.expr();a=self.block();b=None
                if self.eat("else"):b=self.block()
                v=("if",cond,a,b)
        elif t in ("-","!"):v=("unary",t,self.expr(11))
        elif t=="&":
            self.need("mut");v=("borrow_mut",self.name())
        elif t=="[":
            xs=[self.expr()]
            if self.eat(";"):
                count=self.expr();self.need("]");v=("repeat",xs[0],count)
            else:
                while self.eat(",") and self.peek()!="]":xs.append(self.expr())
                self.need("]");v=("array",tuple(xs))
        elif t=="(":
            if self.eat(")"):return ("tuple",())
            v=self.expr()
            if self.eat(","):
                xs=[v]
                while self.peek()!=")":
                    xs.append(self.expr())
                    if not self.eat(","):break
                v=("tuple",tuple(xs))
            self.need(")")
        elif t in ("true","false"):v=("bool",t=="true")
        elif re.fullmatch(r"(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|0[oO][0-7_]+|[0-9][0-9_]*)(?:[iu](?:8|16|32|64|128|size))?",t):
            m=re.fullmatch(r"(.+?)(u8|u16|u32|u64|u128|i128|usize)?",t);n=m.group(1).replace("_","");typ=m.group(2)
            try:value=int(n,0) if n.lower().startswith(("0x","0b","0o")) else int(n)
            except ValueError:raise Unsupported(f"unsupported integer literal {t}")
            v=("literal",value,typ)
        elif re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*",t):
            if self.eat("::"):
                field=self.pop()
                if self.peek()=="(":v=("path",t,field)
                elif t in TYPES or t in self.types:
                    v=("constant",t,field) if field in ("MAX","MIN","ZERO","ONE","MINUS_ONE") else ("variant",t,field)
                else:raise Unsupported(f"unsupported path {t}::{field}")
            elif t in self.types and self.peek()=="{":
                self.pop();fields=[]
                while self.peek()!="}":
                    name=self.name()
                    e=self.expr() if self.eat(":") else ("name",name)
                    fields.append((name,e))
                    if not self.eat(","):break
                self.need("}");v=("struct",t,tuple(fields))
            else:v=("name",t)
        else:raise Unsupported(f"unsupported expression token {t}")
        while True:
            t=self.peek()
            if t=="(" and minimum<=12:
                if v[0] not in ("name","path"):raise Unsupported("only direct calls supported")
                v=("call",v,self.arguments());continue
            if t=="[" and minimum<=12:
                self.pop();index=self.expr();self.need("]");v=("index",v,index);continue
            if t=="." and minimum<=12:
                self.pop();name=self.pop()
                if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*|[0-9]+",name):raise Unsupported("invalid field")
                if self.peek()=="(":v=("method",v,name,self.arguments())
                else:v=("field",v,name)
                continue
            if t=="?" and minimum<=12:
                self.pop();v=("try",v);continue
            if t=="as" and minimum<=10:
                self.pop();v=("cast",v,self.typ());continue
            prec=self.PREC.get(t,-1)
            if prec<minimum:break
            self.pop();v=("binary",t,v,self.expr(prec+1))
        return v

def parse(function,types=()):
    for attr in function.attributes:
        if attr in ("pub","const") or re.fullmatch(r"(?:inline|allow|doc)(?: |$).*",attr):continue
        raise Unsupported(f"unsupported attribute or qualifier {attr}")
    sig=Parser(function.head,types);params,ret=sig.signature()
    p=Parser(function.body,types);body=p.statements();p.eof()
    if not body:raise Unsupported("empty body")
    return Parsed(function.name,params,ret,body,tuple(sig.mutable_params),tuple(sig.ref_params))

def safe_record_attr(attr,production=False):
    return bool(re.fullmatch(r"(?:repr \( C \)|derive \( (?:Clone|Copy|Debug|Default|PartialEq|Eq)(?: , (?:Clone|Copy|Debug|Default|PartialEq|Eq))* \)|doc(?: |$).*)",attr)) or (production and attr=='cfg_attr ( all ( kani , any ( feature = "contracts" , feature = "closure" ) ) , derive ( kani :: Arbitrary ) )')

def struct_inventory(source,production=False):
    """Only unconditional named-field value records, no generics/tuple structs.
    All duplicate names and conditional records are blocked by the resolver."""
    ts=lex(source);depth=0;i=0;attrs=[];raw={};blocked=set()
    while i<len(ts):
        t=ts[i].text
        if depth==0 and t=="#" and i+1<len(ts) and ts[i+1].text=="[":
            j=balanced(ts,i+1,"[","]");attrs.append(" ".join(x.text for x in ts[i+2:j]));i=j+1;continue
        if depth==0 and t=="struct" and i+2<len(ts):
            name=ts[i+1].text
            if name in raw or name in blocked:blocked.add(name);raw.pop(name,None)
            elif ts[i+2].text=="{" and all(safe_record_attr(a,production) for a in attrs):
                end=balanced(ts,i+2,"{","}");raw[name]=ts[i+3:end];i=end+1;attrs=[];continue
            else:blocked.add(name)
        if t=="{":depth+=1;attrs=[]
        elif t=="}":depth-=1
        elif depth==0 and t==";":attrs=[]
        i+=1
    return raw,blocked

def enum_inventory(source,production=False):
    """Unconditional unit-only enum with implicit discriminants."""
    ts=lex(source);depth=0;i=0;attrs=[];enums={};blocked=set()
    while i<len(ts):
        t=ts[i].text
        if depth==0 and t=="#" and i+1<len(ts) and ts[i+1].text=="[":
            j=balanced(ts,i+1,"[","]");attrs.append(" ".join(x.text for x in ts[i+2:j]));i=j+1;continue
        if depth==0 and t=="enum" and i+2<len(ts):
            name=ts[i+1].text
            if name in enums or name in blocked:blocked.add(name);enums.pop(name,None)
            elif ts[i+2].text=="{" and all(safe_record_attr(a,production) for a in attrs):
                end=balanced(ts,i+2,"{","}");p=Parser(ts[i+3:end]);variants=[]
                try:
                    while p.peek()!="<eof>":
                        n=p.name()
                        if n in variants:raise Unsupported("duplicate enum variant")
                        variants.append(n)
                        if not p.eat(","):break
                    p.eof()
                    if not variants or len(variants)>256:raise Unsupported("unsupported enum cardinality")
                    enums[name]=tuple(variants)
                except Unsupported:blocked.add(name)
                i=end+1;attrs=[];continue
            else:blocked.add(name)
        if t=="{":depth+=1;attrs=[]
        elif t=="}":depth-=1
        elif depth==0 and t==";":attrs=[]
        i+=1
    return enums,blocked

def inherent_methods(source,owners):
    """Inventory simple unconditional impls; unsupported receivers stay blocked.
    Returns exact source fragments plus synthetic signatures for value semantics.
    Trait impls, cfgs, generics, and &mut receivers are not bound.
    """
    from dataclasses import replace
    ts=lex(source);depth=0;i=0;attrs=[];methods={};ambiguous=set();receivers={}
    while i<len(ts):
        t=ts[i].text
        if depth==0 and t=="#" and i+1<len(ts) and ts[i+1].text=="[":
            j=balanced(ts,i+1,"[","]");attrs.append(" ".join(x.text for x in ts[i+2:j]));i=j+1;continue
        if depth==0 and t=="impl" and i+2<len(ts) and ts[i+1].text in owners and ts[i+2].text=="{":
            owner=ts[i+1].text;end=balanced(ts,i+2,"{","}");start=ts[i+2].end
            fs,_,_=inventory(source[start:ts[end].start])
            for f in fs:
                name=owner+"::"+f.name
                if name in methods or name in ambiguous:
                    ambiguous.add(name);methods.pop(name,None);receivers.pop(name,None);continue
                # Preserve original positions for the Rust reference harness.
                original=replace(f,name=name,start=start+f.start,end=start+f.end,line=ts[i+2].line+f.line-1)
                head=list(f.head);body=list(f.body)
                if attrs or not head or head[0].text!="(":
                    ambiguous.add(name);continue
                words=[x.text for x in head[1:4]];receiver=False;mut=False
                if words[:2]==["&","mut"] or words[:1]==["&"] and words[1:2]!=["self"]:
                    ambiguous.add(name);continue
                if words[:1]==["self"]:n=1;receiver=True
                elif words[:2]==["&","self"]:n=2;receiver=True
                elif words[:2]==["mut","self"]:n=2;receiver=True;mut=True
                else:n=0
                token=lambda text:replace(head[0],text=text)
                if receiver:
                    if head[n+1].text not in (",",")"):
                        ambiguous.add(name);continue
                    arg="__rootbit_receiver" if mut else "self"
                    if any(x.text=="__rootbit_receiver" for x in head+body):
                        ambiguous.add(name);continue
                    head=head[:1]+[token(arg),token(":"),token(owner)]+head[n+1:]
                    if mut:body=[token(x) for x in ("let","mut","self","=","__rootbit_receiver",";")]+body
                convert=lambda tokens:[replace(x,text=owner) if x.text=="Self" else x for x in tokens]
                methods[name]=replace(original,head=convert(head),body=convert(body));receivers[name]=receiver
            i=end+1;attrs=[];continue
        if t=="{":depth+=1;attrs=[]
        elif t=="}":depth-=1
        elif depth==0 and t==";":attrs=[]
        i+=1
    return methods,receivers,ambiguous

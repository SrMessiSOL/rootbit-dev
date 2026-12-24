"""Conservative lexical inventory and a deliberately small typed Rust parser.

No macro expansion, compilation, imports, or execution of input source here.
Unrecognized grammar must produce a diagnostic, never a guessed translation.
"""
from dataclasses import dataclass
import re

TYPES={"u64","u128","i128","bool"}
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
    multi=("::","->","=>","==","!=","<=",">=","&&","||","<<",">>","+=","-=","*=","/=","..=","..")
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

class Parser:
    def __init__(self,tokens):
        self.ts=tokens;self.i=0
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
        if t not in TYPES:raise Unsupported(f"unsupported type {t}")
        return t
    def eof(self):
        if self.peek()!="<eof>":raise Unsupported(f"trailing syntax {self.peek()}")
    def signature(self):
        self.need("(");params=[]
        if self.peek()!=")":
            while True:
                name=self.name();self.need(":");t=self.typ()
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
                self.pop();name=self.name();typ=self.typ() if self.eat(":") else None
                self.need("=");e=self.expr();self.need(";");stm.append(("let",name,typ,e))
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
                if self.eat(";"):
                    if e[0]!="if":raise Unsupported("unsupported expression statement")
                    stm.append(("statement",e))
                elif self.peek()==closing:
                    stm.append(("tail",e))
                elif e[0]=="if":
                    stm.append(("statement",e))
                else:raise Unsupported(f"expected semicolon or block end, got {self.peek()}")
        return stm
    def block(self):
        self.need("{");stm=self.statements("}");self.need("}");return stm
    # Rust precedence for the supported subset. Shifts and bitwise operators
    # intentionally excluded rather than silently lowered.
    PREC={"||":1,"&&":2,"==":3,"!=":3,"<":3,">":3,"<=":3,">=":3,
          "+":4,"-":4,"*":5,"/":5,"%":5}
    def expr(self,minimum=0):
        t=self.pop()
        if t=="if":
            cond=self.expr();a=self.block();b=None
            if self.eat("else"):b=self.block()
            v=("if",cond,a,b)
        elif t in ("-","!"):v=("unary",t,self.expr(7))
        elif t=="(":v=self.expr();self.need(")")
        elif t in ("true","false"):v=("bool",t=="true")
        elif re.fullmatch(r"(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|0[oO][0-7_]+|[0-9][0-9_]*)(?:[iu](?:8|16|32|64|128|size))?",t):
            m=re.fullmatch(r"(.+?)(u64|u128|i128)?",t);n=m.group(1).replace("_","");typ=m.group(2)
            try:value=int(n,0) if n.lower().startswith(("0x","0b","0o")) else int(n)
            except ValueError:raise Unsupported(f"unsupported integer literal {t}")
            v=("literal",value,typ)
        elif re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*",t):
            if self.eat("::"):
                field=self.pop()
                if t not in TYPES or field not in ("MAX","MIN"):raise Unsupported(f"unsupported path {t}::{field}")
                v=("constant",t,field)
            else:v=("name",t)
        else:raise Unsupported(f"unsupported expression token {t}")
        while True:
            t=self.peek()
            if t=="." and minimum<=8:
                self.pop();name=self.name();self.need("(");args=[]
                if self.peek()!=")":
                    while True:
                        if self.peek().startswith('"'):args.append(("message",self.pop()))
                        else:args.append(self.expr())
                        if not self.eat(",") or self.peek()==")":break
                self.need(")");v=("method",v,name,args);continue
            if t=="as" and minimum<=6:
                self.pop();v=("cast",v,self.typ());continue
            prec=self.PREC.get(t,-1)
            if prec<minimum:break
            self.pop();v=("binary",t,v,self.expr(prec+1))
        return v

def parse(function):
    for attr in function.attributes:
        if attr in ("pub","const") or re.fullmatch(r"(?:inline|allow|doc)(?: |$).*",attr):continue
        raise Unsupported(f"unsupported attribute or qualifier {attr}")
    params,ret=Parser(function.head).signature()
    p=Parser(function.body);body=p.statements();p.eof()
    if not body:raise Unsupported("empty body")
    return Parsed(function.name,params,ret,body)

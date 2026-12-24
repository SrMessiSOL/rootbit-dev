"""Explicit direct sibling module imports and constexpr inventory.
No Cargo resolution, re-exports, glob imports, aliases or cfg evaluation.
Pinned production root bindings are separately enabled by a verified source hash.
"""
import re
from .parser import lex,balanced,Parser,Unsupported

def module_items(source):
    ts=lex(source);depth=0;i=0;attrs=[];mods=set();imports=[];constants={};ambiguous=set()
    while i<len(ts):
        t=ts[i].text
        if depth==0 and t=="#" and i+1<len(ts) and ts[i+1].text=="[":
            j=balanced(ts,i+1,"[","]");attrs.append(" ".join(x.text for x in ts[i+2:j]));i=j+1;continue
        if depth==0 and t in ("use","mod","const") and not (t=="const" and i+1<len(ts) and ts[i+1].text=="fn"):
            j=i+1;nest=0
            while j<len(ts):
                x=ts[j].text
                if x in ("{","(","["):nest+=1
                elif x in ("}",")","]"):nest-=1
                if x==";" and nest==0:break
                # Inline modules intentionally not linked.
                if t=="mod" and x=="{":break
                j+=1
            if j<len(ts) and ts[j].text==";":
                words=[x.text for x in ts[i+1:j]];public=i>0 and ts[i-1].text=="pub"
                if not attrs:
                    if t=="mod" and len(words)==1:mods.add(words[0])
                    elif t=="use" and words[:2]==["crate","::"]:
                        tail=words[2:];module=None;names=[]
                        if len(tail)==1:names=tail
                        elif tail[0]=="{" and tail[-1]=="}":names=tail[1:-1:2] if all(x=="," for x in tail[2:-1:2]) else []
                        elif len(tail)>=3 and tail[1]=="::":
                            module=tail[0]
                            if len(tail)==3:names=tail[2:]
                            elif tail[2]=="{" and tail[-1]=="}":names=tail[3:-1:2] if all(x=="," for x in tail[4:-1:2]) else []
                        if names and all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*",n) for n in names):imports.extend((module,n) for n in names)
                    elif t=="const" and len(words)>3 and words[1]==":" and "=" in words:
                        name=words[0]
                        if name in constants or name in ambiguous:ambiguous.add(name);constants.pop(name,None)
                        else:constants[name]=(tuple(ts[i+1:j]),public)
                i=j+1;attrs=[];continue
        if t=="{":depth+=1;attrs=[]
        elif t=="}":depth-=1
        elif depth==0 and t==";":attrs=[]
        i+=1
    return mods,imports,constants,ambiguous

def bind_modules(contexts,pinned_root=False):
    """contexts maps relative .rs paths to (resolver, source)."""
    root=contexts.get("lib.rs") or contexts.get("main.rs")
    if not root:return
    rr,root_source=root
    modules=rr.mods
    if pinned_root:modules=modules|{"v16","wide_math"} # exact pinned cfg(not(kani)) root
    for rel,(r,source) in contexts.items():
        if "/" in rel:continue
        if rel not in ("lib.rs","main.rs") and rel[:-3] not in modules:continue
        for mod,name in r.import_specs:
            target=rr if mod is None else contexts.get(mod+".rs",(None,None))[0] if mod in modules else None
            if target is None or target is r:continue
            if name in target.functions and name not in target.duplicate and "pub" in target.functions[name].attributes:
                r.bind(name,target,mod or "root",False)
            elif name in target.constants and target.constants[name][1]:
                r.bind(name,target,mod or "root",True)

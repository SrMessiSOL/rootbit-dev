"""Local, declaration-only, content-pinned packages. No build scripts or network."""
import hashlib
import json
import re
from pathlib import Path
from .language import check,ident
from .codec import MAX_SOURCE

MANIFEST='Rootbit.json'
LOCK='Rootbit.lock'

def read(path):
    check(path.is_file() and path.stat().st_size<=MAX_SOURCE,f'invalid or oversized file {path}')
    return path.read_bytes()

def create(folder):
    ident(folder.name)
    folder.mkdir()
    (folder/'src').mkdir()
    (folder/MANIFEST).write_text(json.dumps(dict(name=folder.name,version='0.1.0'),indent=2)+'\n')
    (folder/LOCK).write_text('{}\n')
    (folder/'src/main.root').write_text(f'program {folder.name}\naccount state signer mut owned value:u64\nstate.value = state.value + 1\naccept\n')

def local(base,rel):
    p=base/rel
    check(p.resolve().is_relative_to(base.resolve()),'path outside project')
    return p

def lock(base):
    meta=json.loads(read(local(base,MANIFEST)))
    check(isinstance(meta,dict) and isinstance(meta.get('name'),str),'invalid project')
    deps=json.loads(read(local(base,LOCK)))
    check(isinstance(deps,dict) and len(deps)<=64,'invalid lock')
    for k,v in deps.items():
        ident(k)
        check(isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v),'invalid dependency hash')
    return deps

def validate(data):
    from .frontend import lower_errors
    from .features import functions
    for line in functions(lower_errors(data.decode())).splitlines():
        s=line.strip()
        check(not s or s.startswith(('#','fn ','struct ','enum ','checked enum ','type ')),'libraries may contain declarations only')
    return hashlib.sha256(data).hexdigest()

def change(base,source=None,remove=None):
    deps=lock(base)
    if source:
        key=ident(source.stem)
        data=read(source)
        digest=validate(data)
        path=local(base,'vendor/'+digest+'.root')
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            with path.open('xb') as f:f.write(data)
        check(read(path)==data,'vendor hash mismatch')
        deps[key]=digest
    else:
        check(remove in deps,'unknown package')
        del deps[remove]
    check(len(deps)<=64,'too many packages')
    local(base,LOCK).write_text(json.dumps(deps,sort_keys=True,indent=2)+'\n')

def source(path):
    text=read(path).decode()
    if not re.search(r'(?m)^\s*use\s+',text):return text
    base=path.resolve().parent.parent
    deps=lock(base)
    output=[]
    namespaces={}
    old_names = set()
    total=len(text)
    for line in text.splitlines():
        m=re.fullmatch(r'\s*use\s+(\w+)(?:\s+as\s+(\w+))?\s*',line)
        if m:
            name=m[1]
            check(name in deps,'missing package '+name)
            data=read(local(base,'vendor/'+deps[name]+'.root'))
            check(validate(data)==deps[name],'package integrity failure')
            total+=len(data)
            check(total<=MAX_SOURCE,'project too large')
            line=data.decode()
            if m[2]:
                alias=ident(m[2])
                check(alias not in namespaces,'duplicate namespace '+alias)
                exports=set(re.findall(r'(?m)^\s*(?:fn|type|error|struct|(?:checked\s+)?enum)\s+(\w+)',line))
                prefix=alias+'__'
                check(prefix not in text,'reserved module prefix '+prefix)
                new_names = {prefix + export for export in exports}
                check(old_names.isdisjoint(new_names), 'module name collision')
                old_names.update(new_names)
                namespaces[alias]=exports
                def scope(token):
                    value=token[0]
                    if line[token.end():].lstrip().startswith(':'):
                        return value
                    return prefix+value if value in exports else value
                line=re.sub(r'"(?:[^"\\]|\\.)*"|#[^\n]*|\b\w+\b',scope,line)
        elif '::' in line:
            def resolve(token):
                if token[1] is None:return token[0]
                alias,member=token.groups()
                check(member in namespaces.get(alias,()),'unknown module member '+token[0])
                return alias+'__'+member
            line=re.sub(r'"(?:[^"\\]|\\.)*"|#.*|\b(\w+)::(\w+)\b',resolve,line)
        output.append(line)
    return '\n'.join(output)

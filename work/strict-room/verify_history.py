"""Read only pinned objects of a trusted local clone. Never import checkout files."""
import hashlib, io, subprocess, zipfile, sys
def git(*args):
    return subprocess.check_output(['/usr/bin/git','--no-replace-objects','-C',sys.argv[1],*args])
def need(ok):
    if not ok:
        raise ValueError("unexpected object or manifest")
head='a2d82598a68fb6f48b3da1cb2c0e98bc06f9802c'
chain=git('rev-list','--first-parent',head).decode().splitlines()
for prefix in ('c6b0237f','67fbb538','47bde0a8','679338bb','d401a747','a2d82598'):
    rev,=[item for item in chain if item.startswith(prefix)]
    files={}
    for record in git('ls-tree','-rz',rev).split(b'\0')[:-1]:
        header,path=record.split(b'\t',1)
        mode,typ,oid=header.split()
        need(typ==b'blob' and mode in (b'100644',b'100755'))
        files[path.decode()]=oid
    batch=subprocess.run(['/usr/bin/git','--no-replace-objects','-C',sys.argv[1],'cat-file','--batch'],input=b'\n'.join(files.values())+b'\n',stdout=subprocess.PIPE,check=True)
    buf=io.BytesIO(batch.stdout)
    data={}
    for path,oid in files.items():
        name,kind,n=buf.readline().split()
        need(name==oid and kind==b'blob')
        data[path]=buf.read(int(n))
        need(buf.read(1)==b'\n')
    rows=data.pop('SHA256SUMS').decode().splitlines()
    hashes={p:h for h,p in (line.split('  ',1) for line in rows)}
    need(len(rows)==len(hashes) and hashes=={p:hashlib.sha256(v).hexdigest() for p,v in data.items()})
    import json
    data["finance.root"]=data["compare/full.root"]
    for name,folder in (("portfolio","examples/v24"),("orders","examples/v27"),("quotes","examples/v34"),("fees","examples/v25"),("case","sdk")):
        source=folder+"/"+("rent" if name=="case" else name)
        if source+".json" not in data: continue
        if name!="case":data[name+".root"]=data[source+".root"]
        value=json.loads(data[source+".json"])[0]
        if name=="case":value.pop("expect",None)
        data[name+".json"]=json.dumps(value,indent=2).encode()
    with zipfile.ZipFile(io.BytesIO(data['docs/compiler.zip'])) as z:
        need(len(z.namelist())==len(set(z.namelist())))
        for item in z.infolist():
            if item.filename not in data or item.file_size!=len(data[item.filename]):print(repr(item.filename),item.file_size)
            need(item.filename in data and item.file_size==len(data[item.filename]) and z.read(item)==data[item.filename])
        print(rev,len(rows),'manifest entries;',len(z.namelist()),'ZIP files identical')

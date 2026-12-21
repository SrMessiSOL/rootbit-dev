"""Rerun pinned finance builds and compare both local v3.6 profiles."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import sha256
import json, sys, subprocess, shutil
from report35 import load, flat


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def replay(name):
    spec=record['accepted'].get(name)
    profile=name in ('speed','dense')
    impl='rootbit' if profile or name in ('rootbit','crust') else name
    folder=dest/name
    binary=folder/'bin'/impl/('kernels.so' if name=='rattle' else 'full.so')
    binary.parent.mkdir(parents=True)
    if profile or name=='rootbit':
        flag={'speed':'--inline-power','dense':'--dense','rootbit':'--range-opt'}[name]
        subprocess.run([sys.executable,'rootbit.py',flag,'--compact-errors',
                        'compare/full.root','-o',binary],check=True)
    else:
        shutil.copy(crust if name=='crust' else source/'bin'/impl/binary.name,binary)
    if spec and spec['elf']!=digest(binary):
        raise ValueError(name+' binary changed')
    shutil.copy(source/'full.csv',folder/'full.csv')
    output=folder/'result.csv'
    with output.open('wb') as f:
        subprocess.run([runner,'--full',impl],cwd=folder,stdout=f,check=True)
    if spec and spec['results']!=digest(output):
        raise ValueError(name+' measurements changed')
    size=binary.stat().st_size
    rows=load(output,impl,size)
    costs=sorted(flat(rows))
    result=dict(mean=sum(costs)/len(costs),p95=costs[132999],maximum=max(costs),
                bytes=size,elf=digest(binary),results=digest(output),
                means=[sum(r)/len(r) for r in rows])
    if profile:
        rejected=folder/'rejected.csv'
        with rejected.open('wb') as f:
            subprocess.run([runner.with_name('rejections'),binary,source/'bad.csv'],stdout=f,check=True)
        result['rejected']=len(flat(load(rejected,None,0)))
    return name,result


if __name__=='__main__':
    runner,source,crust,dest=map(lambda s:Path(s).resolve(),sys.argv[1:])
    record=json.loads(Path('compare/range35.json').read_text())
    for filename,expected in record['inputs'].items():
        if digest(source/filename)!=expected:raise ValueError(filename)
    dest.mkdir()
    names=[k for k in record['accepted'] if k!='baseline']+['speed','dense']
    with ThreadPoolExecutor(4) as pool:
        data=dict(pool.map(replay,names))
    (dest/'summary.json').write_text(json.dumps(data,indent=2)+'\n')

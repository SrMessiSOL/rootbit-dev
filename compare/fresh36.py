"""Replay two fresh seeds using the unchanged oracle and pinned builds."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,sys,subprocess,shutil
from replay36 import digest,load,flat


def run(name):
    impl='rootbit' if name in ('finance','speed','crust') else name
    path=folder/name
    binary=path/'bin'/impl/('kernels.so' if name=='rattle' else 'full.so')
    binary.parent.mkdir(parents=True)
    original=build if name=='finance' else matrix/name/'bin'/impl/binary.name
    shutil.copy(original,binary)
    expected=plan['elf'] if name=='finance' else reference[name]['elf']
    if digest(binary)!=expected:raise ValueError(name)
    shutil.copy(folder/'full.csv',path/'full.csv')
    out=path/'result.csv'
    with out.open('wb') as f:
        subprocess.run([runner,'--full',impl],cwd=path,stdout=f,check=True)
    rows=load(out,impl,binary.stat().st_size)
    costs=sorted(flat(rows))
    stats=dict(mean=sum(costs)/len(costs),p95=costs[132999],maximum=max(costs),
               bytes=binary.stat().st_size,elf=expected,results=digest(out),
               means=[sum(r)/len(r) for r in rows])
    if name=='finance':
        bad=path/'rejected.csv'
        with bad.open('wb') as f:
            subprocess.run([runner.with_name('rejections'),binary,folder/'bad.csv'],stdout=f,check=True)
        stats['rejected']=len(flat(load(bad,None,0)))
        stats['rejection_results']=digest(bad)
    return name,stats


if __name__=='__main__':
    runner,matrix,oracle,dest=map(lambda s:Path(s).resolve(),sys.argv[1:5])
    next_profile='--next' in sys.argv
    plan=json.loads(Path('compare/next36-plan.json' if next_profile else 'compare/plan36.json').read_text())
    reference=json.loads(Path('compare/results36.json').read_text())
    dest.mkdir()
    build=dest/'candidate.so'
    subprocess.run([sys.executable,'rootbit.py','--finance-next' if next_profile else '--finance-opt','--compact-errors',
                    'compare/full.root','-o',build],check=True)
    if digest(build)!=plan['elf']:raise ValueError('candidate changed')
    names=['finance','speed']+[n for n in reference if n not in ('speed','dense','rootbit')]
    summary=[]
    for seed,invalid in plan['seeds']:
        folder=dest/str(seed)
        folder.mkdir()
        with (folder/'full.csv').open('wb') as f:
            subprocess.run([sys.executable,'compare/full.py',oracle,'--joint',str(seed)],stdout=f,check=True)
        with (folder/'bad.csv').open('wb') as f:
            subprocess.run([sys.executable,'compare/reject35.py',oracle,folder/'full.csv',str(invalid)],stdout=f,check=True)
        with ThreadPoolExecutor(5) as pool:
            results=dict(pool.map(run,names))
        summary.append(dict(seed=seed,rejection_seed=invalid,results=results,
                            inputs={f:digest(folder/f) for f in ('full.csv','bad.csv')}))
        (dest/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        print(seed,results['finance']['mean'],flush=True)

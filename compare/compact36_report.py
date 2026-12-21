"""Validate recorded LiteSVM runs and summarize paired selectors."""
import csv, hashlib, json, sys
from pathlib import Path

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(ok, context):
    if not ok:
        raise ValueError(context)

def report(root):
    ref = json.loads(Path('compare/next36.json').read_text())[0]['results']
    names = ['rootbit'] + sorted(set(ref)-{'finance','speed'})
    logs = {}
    for file in ('matrix.log','candidate.log'):
        for line in (root/file).read_text().splitlines():
            seed, name, elf, sha = line.split()
            require((seed,name) not in logs, line)
            logs[seed,name] = elf,sha
    candidate = root/'candidate.so'
    seeds = (root/'seeds').read_text().split()
    require(len(set(seeds)) == len(seeds) == 2 and len(names)==12, 'matrix')
    for seed in seeds:
        folder = root/seed
        runs = {}
        for name in names+['rootbit-bad']:
            bad = name.endswith('-bad')
            file = folder/(name+'.csv')
            elf,sha = logs[seed,name]
            size = candidate.stat().st_size
            if name.startswith('rootbit'):
                expected = digest(candidate)
            else:
                expected,size = ref[name]['elf'],ref[name]['bytes']
            require(elf==expected and sha==digest(file),file)
            values = []
            with file.open() as stream:
                for i,row in enumerate(csv.DictReader(stream)):
                    op,case = divmod(i,10000)
                    require((int(row['operation']),int(row['case']))==(op+1,case),(name,i))
                    if bad:
                        require(row['status']=='1',i)
                    else:
                        require(int(row['bytes'])==size and row['group']=='full' and
                                row['impl']==('rootbit' if name=='crust' else name),(name,i))
                    values.append(int(row['cu']))
            require(len(values)==140000 and min(values)>0,file)
            runs[name]=dict(mean=sum(values)/len(values),p95=sorted(values)[132999],
                            maximum=max(values),bytes=size,elf=elf,results=sha,
                            cu_by_op=[sum(values[i:i+10000])/10000 for i in range(0,len(values),10000)])
        delta = [min(v[1:])-v[0] for v in zip(*(runs[k]['cu_by_op'] for k in names))]
        yield dict(seed=int(seed),rejection_seed=int(seed)+1,inputs=digest(folder/'full.csv'),
                   invalid_inputs=digest(folder/'bad.csv'),lead=delta,results=runs)

if __name__=='__main__':
    print(json.dumps(list(report(Path(sys.argv[1]))),indent=2))

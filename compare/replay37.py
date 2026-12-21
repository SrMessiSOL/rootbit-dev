"""Verify public-format receipts using Python only. No ELF or benchmark code is executed."""
import csv,hashlib,json,sys
from pathlib import Path

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(valid,what):
    if not valid:raise ValueError(str(what))

def verify(folder):
    refs=json.loads(Path(__file__).with_name('next36.json').read_text())[0]['results']
    manifest=json.loads((folder/'results.json').read_text())
    require(len(manifest)==1,'one seed required')
    data=manifest[0]
    work=folder/str(data['seed'])
    require(data['rejection_seed']==data['seed']+1,'wrong paired seed')
    for file,key in [('full.csv','inputs'),('bad.csv','invalid_inputs')]:
        require(digest(work/file)==data[key],file)
        with (work/file).open() as stream:
            n=0
            for n,line in enumerate(stream,1):
                case,op,_=line.split(',',2)
                require((int(op)-1,int(case))==divmod(n-1,10000),(file,n))
            require(n==140000,file)
    names=['rootbit']+sorted(set(refs)-{'finance','speed'})
    require(len(names)==12 and set(data['results'])==set(names+['rootbit-bad']),'wrong roster')
    best=[2**64]*140000
    for name in names+['rootbit-bad']:
        entry=data['results'][name]
        if name.startswith('rootbit'):
            image=folder/'candidate.so'
            expected,size=digest(image),image.stat().st_size
        else:expected,size=refs[name]['elf'],refs[name]['bytes']
        path=work/(name+'.csv')
        require(entry['elf']==expected and digest(path)==entry['results'] and entry['bytes']==size,name)
        values=[]
        with path.open() as stream:
            for i,row in enumerate(csv.DictReader(stream)):
                require((int(row['operation'])-1,int(row['case']))==divmod(i,10000),(name,i))
                if name=='rootbit-bad':require(row['status']=='1',i)
                else:
                    require(row['impl']==('rootbit' if name=='crust' else name) and
                        row['group']=='full' and int(row['bytes'])==size,i)
                values.append(int(row['cu']))
        require(len(values)==140000 and min(values)>0,name)
        stats=[sum(values)/len(values),sorted(values)[132999],max(values)]
        means=[sum(values[i:i+10000])/10000 for i in range(0,len(values),10000)]
        require(stats==[entry[k] for k in ('mean','p95','maximum')] and means==entry['cu_by_op'],name)
        if name=='rootbit':ours=values
        elif name!='rootbit-bad':best=list(map(min,best,values))
        print(name,*stats,size)
    margins=[min(row[1:])-row[0] for row in zip(*(data['results'][k]['cu_by_op'] for k in names))]
    require(margins==data['lead'],'margins')
    print('Operation wins',sum(v>0 for v in margins),'ties',margins.count(0))
    print('Input wins, ties, losses',*[sum((x>y)-(x<y)==s for x,y in zip(ours,best)) for s in (-1,0,1)])

if __name__=='__main__':verify(Path(sys.argv[1]))

"""Verify a private ten-seed, full-kernel LiteSVM run from captured receipts."""
import hashlib,json,sys,time
from collections import Counter
from pathlib import Path

def require(test,context):
    if not test:raise ValueError(context)

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def read_log(root):
    out={}
    for filename in ('peers.log','ours.log'):
        for row in (root/filename).read_text().splitlines():
            seed,name,image,result=row.split()
            require((seed,name) not in out,'duplicate log record')
            out[seed,name]=(image,result)
    return out

def replacements(root,roster):
    sub=root/'supplement'
    patch={}
    folder=sub/'unique'
    cases=(folder/'full.csv').read_text().splitlines()
    require(len(cases)==4,'replacement count')
    for line in (sub/'map.csv').read_text().splitlines():
        seed,case,index=line.split(',')
        fields=cases[int(index)].split(',')
        require(fields[:2]==[index,'11'] and len(fields)==17,'replacement selector')
        patch[seed,100000+int(case)]=(int(index),','.join(fields[2:11]).encode())
    require(len(patch)==4,'replacement map')
    costs={}
    for row in (sub/'receipts.log').read_text().splitlines():
        tag,name,elf,sha=row.split()
        file=folder/(name+'.csv')
        require(tag=='unique' and name not in costs and elf==roster[name]['elf'] and digest(file)==sha,file)
        vals=[]
        for i,line in enumerate(file.read_text().splitlines()[1:]):
            who,group,op,case,cu,n=line.split(',')
            require([who,group,op,case]==['rootbit' if name=='crust' else name,'full','11',str(i)]
                    and int(n)==roster[name]['bytes'] and int(cu)>0,file)
            vals.append(int(cu))
        require(len(vals)==4,file)
        costs[name]=vals
    require(costs.keys()==roster.keys(),'supplement roster')
    return patch,costs

def main(root,wait=False,distinct=False):
    seeds=(root/'seeds').read_text().split()
    require(len(set(seeds))==len(seeds)==10 and all(s.isdecimal() for s in seeds),'seeds')
    roster=json.loads((Path(__file__).parent/'next36.json').read_text())[0]['results']
    roster={k:v for k,v in roster.items() if k not in ('speed','finance')}
    roster['rootbit']=dict(elf=digest(root/'standard.so'),bytes=(root/'standard.so').stat().st_size)
    require(len(roster)==12,'roster')
    patch,extras=replacements(root,roster) if distinct else ({},{})
    seen=set()
    hist={k:[Counter() for _ in range(14)] for k in roster}
    counts=[[0,0,0] for _ in range(14)]
    slower=[]
    inputs={}
    for seed in seeds:
        folder=root/seed
        file=folder/'full.csv'
        inputs[seed]=digest(file)
        with file.open('rb') as f:
            for i,line in enumerate(f):
                case,op,*values=line.split(b',')
                require(divmod(i,10000)==(int(op)-1,int(case)) and len(values)==15 and values[9]==b'1',i)
                if distinct and op==b'11':
                    key=b','.join(values[:9])
                    require((key in seen)==((seed,i) in patch),'duplicate map')
                    if (seed,i) in patch:key=patch[seed,i][1]
                    require(key not in seen,'replacement collision')
                    seen.add(key)
            require(i==139999,'input count')
        costs={}
        for name,entry in roster.items():
            while wait and (seed,name) not in read_log(root):
                require(not any((root/n).stat().st_size for n in ('peers.err','ours.err')),'runner error')
                time.sleep(3)
            file=folder/(name+'.csv')
            require(read_log(root)[seed,name]==(entry['elf'],digest(file)),file)
            impl=b'rootbit' if name=='crust' else name.encode()
            size=str(entry['bytes']).encode()
            vals=costs[name]=[]
            with file.open('rb') as f:
                require(next(f).strip()==b'impl,group,operation,case,cu,bytes',file)
                for i,line in enumerate(f):
                    who,group,op,case,cu,n=line.rstrip().split(b',')
                    require(who==impl and group==b'full' and size==n and
                            divmod(i,10000)==(int(op)-1,int(case)) and int(cu)>0,(file,i))
                    vals.append(int(cu))
            require(len(vals)==140000,file)
            for (batch,pos),(idx,_) in patch.items():
                if batch==seed:vals[pos]=extras[name][idx]
            for j,c in enumerate(hist[name]):c.update(vals[j*10000:j*10000+10000])
        ours=costs.pop('rootbit')
        for i,(x,y) in enumerate(zip(ours,map(min,*costs.values()),strict=True)):
            counts[i//10000][1+(x>y)-(x<y)]+=1
            if x>y:slower.append([seed,i//10000+1,i%10000,x,y,[k for k,v in costs.items() if v[i]==y]])
        print(seed,list(map(sum,zip(*counts))),flush=True,file=sys.stderr)
    require(len(read_log(root))==120,'extra entries')
    if distinct:require(len(seen)==100000,'rent count')
    results={}
    for name,groups in hist.items():
        require(all(sum(g.values())==100000 for g in groups),name)
        h=sum(groups,Counter())
        def mean(c):return sum(k*v for k,v in c.items())/sum(c.values())
        def quantile(rank):
            for x in sorted(h):
                rank-=h[x]
                if rank<=0:return x
        results[name]=dict(mean=mean(h),p95=quantile(1330000),maximum=max(h),
                           operations=list(map(mean,groups)),elf=roster[name]['elf'],bytes=roster[name]['bytes'])
    print(json.dumps(dict(inputs=inputs,results=results,outcomes=counts,losses=slower,**({'replacements':4} if distinct else {})),indent=2))

if __name__=='__main__':main(Path(sys.argv[1]),'--wait' in sys.argv,'--distinct' in sys.argv)

"""Build pooled dashboard metrics from verified local LiteSVM receipts."""
import json
import statistics
import sys
from pathlib import Path
from compare.report37 import NAMES, OPS, SEEDS, report, require, samples, stats

def build(root):
    repo=Path(__file__).resolve().parents[1]
    dest=repo/'docs/evidence'
    data=report(root)
    require(data==json.loads((repo/'compare/release37/aggregate.json').read_text()),'aggregate')
    groups={'All operations':{},**{op:{} for op in OPS}}
    for key in NAMES:
        rows=[]
        for batch,seed in zip('ab',SEEDS):
            folder=root/batch/'standard'
            manifest,=json.loads((folder/'results.json').read_text())
            require(manifest['seed']==seed,'seed')
            rows.append(samples(folder,manifest,key))
        total=data[key]
        pooled=rows[0]+rows[1]
        groups['All operations'][key]=dict(**stats(pooled),bytes=total['bytes'],median=statistics.median(pooled))
        for i,op in enumerate(OPS):
            v=sorted(n for row in rows for n in row[i*10000:(i+1)*10000])
            require(len(v)==20000 and sum(v)/len(v)==total['operations'][i],op)
            groups[op][key]=dict(mean=total['operations'][i],median=statistics.median(v),
                                 p95=v[18999],maximum=v[-1],bytes=total['bytes'])
    dest.mkdir(exist_ok=True)
    content=json.dumps(groups,separators=(',',':'))
    (repo/'docs/finance37.js').write_text('study.full='+content+';\n')
    (dest/'finance37.json').write_text(json.dumps(dict(seeds=SEEDS,metrics=groups,
        outcomes=data['rootbit']['wins_ties_losses'],outcome_order=['wins','ties','losses'],
        profile='--compact-errors --finance37',roster='pinned',cases_per_operation_per_seed=10000),indent=2)+'\n')

if __name__=='__main__':
    build(Path(sys.argv[1]))

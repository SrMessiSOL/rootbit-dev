"""Aggregate both paired runs, checking IDs, status and baseline receipts."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys


def read(file, accepted, size):
    data = {}
    with file.open() as stream:
        for row in csv.DictReader(stream):
            key = int(row['operation']), int(row['case'])
            if accepted:
                if (int(row['bytes']),row['impl'],row['group']) != (size,'rootbit','full'):
                    raise ValueError('wrong program')
            elif row['status']!='1':
                raise ValueError('unexpected error')
            if key in data or not (1<=key[0]<=14 and 0<=key[1]<10000 and int(row['cu'])>0):
                raise ValueError('bad ID or cost')
            data[key] = int(row['cu'])
    if len(data)!=140000:
        raise ValueError('incomplete coverage')
    return data


def stats(data):
    values = sorted(data.values())
    return dict(mean=sum(values)/len(values),p95=values[132999],maximum=values[-1])


def compare(base,trim):
    gains = [base[k]-trim[k] for k in base]
    return dict(base=stats(base),trim=stats(trim),improved=sum(i>0 for i in gains),
                tied=gains.count(0),slower=sum(i<0 for i in gains),
                delta=[sum(base[op,i]-trim[op,i] for i in range(10000))/10000
                       for op in range(1,15)])


def report(folder):
    out = []
    for row in json.loads(Path('compare/next36.json').read_text()):
        result = {k:row[k] for k in ('seed','rejection_seed','inputs')}
        for lane,field in [('full','results'),('bad','rejection_results')]:
            files = [folder/f"{row['seed']}-{m}-{lane}.csv" for m in ('base','trim')]
            hashes = [sha256(f.read_bytes()).hexdigest() for f in files]
            if hashes[0]!=row['results']['finance'][field]:
                raise ValueError('unexpected baseline')
            result[lane] = compare(read(files[0],lane=='full',7760),read(files[1],lane=='full',7560))
            result[lane]['hashes'] = hashes
        out.append(result)
    return out


if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1])), indent=2))

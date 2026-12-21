"""Aggregate two verified release runs. Usage: python3 -ISB compare/report37.py RECEIPTS"""
import csv
import hashlib
import json
import sys
from pathlib import Path

NAMES = dict(rootbit="Rootbit", assembly="Handwritten sBPF", c="Optimized C",
             rust="Optimized Rust", lean="Lean-SVM", pinocchio="Pinocchio",
             anchor="Anchor", typesol="TypeSOL", quasar="Quasar", rattle="Rattle",
             sated="Sated", crust="Crust")
OPS = ["Wallet allowance", "Receipt claim", "Input-fee swap", "Output-fee swap",
       "Add liquidity", "Remove liquidity", "Pump purchase", "Fee schedule",
       "Vesting", "Vault coverage", "Rent transition", "Compute budget",
       "Leader priority", "Block admission"]
SEEDS = [300377153748466, 342684806868047]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def samples(path, manifest, name):
    entry = manifest['results'][name]
    raw = path / str(manifest['seed']) / (name + '.csv')
    require(digest(raw) == entry['results'], str(raw))
    with raw.open(encoding='ascii') as stream:
        reader = csv.reader(stream)
        require(next(reader) == ['impl','group','operation','case','cu','bytes'], name)
        values = []
        for index, (impl, group, op, case, cu, size) in enumerate(reader):
            require((int(op)-1, int(case)) == divmod(index, 10000), index)
            require(impl == ('rootbit' if name == 'crust' else name)
                    and group == 'full' and int(size) == entry['bytes'], name)
            values.append(int(cu))
    require(len(values) == 140000 and min(values) > 0, name)
    return values


def stats(values):
    require(len(values) == 280000, 'two complete runs required')
    return dict(mean=sum(values)/len(values), p95=sorted(values)[265999], maximum=max(values))


def report(root):
    published = Path(__file__).with_name('release37')
    totals = {k: [] for k in [*NAMES, 'initialized']}
    identity = {}
    for run, seed in zip('ab', SEEDS):
        for mode in ['standard', 'initialized']:
            path = root / run / mode
            file = path / 'results.json'
            require(digest(file) == digest(published / f'{seed}-{mode}.json'), file)
            data, = json.loads(file.read_text())
            require(data['seed'] == seed and data['rejection_seed'] == seed+1, seed)
            require(digest(path/'candidate.so') == data['results']['rootbit']['elf'], mode)
            require(digest(path/str(seed)/'full.csv') == data['inputs'], seed)
            if mode == 'standard':
                standard = data
            else:
                require(standard['inputs'] == data['inputs'], seed)
                for name in NAMES.keys() - {'rootbit'}:
                    require(data['results'][name] == standard['results'][name], name)
            for name in NAMES if mode == 'standard' else ['rootbit']:
                key = name if mode == 'standard' else mode
                entry = data['results'][name]
                pair = (entry['elf'], entry['bytes'])
                require(identity.setdefault(key, pair) == pair, key)
                totals[key].extend(samples(path, data, name))
    best = list(map(min, *(totals[k] for k in NAMES if k != 'rootbit')))
    results = {}
    for name, values in totals.items():
        by_op = [sum(values[i:i+10000]) for i in range(0, 280000, 10000)]
        results[name] = dict(**stats(values), bytes=identity[name][1],
                             operations=[(a+b)/20000 for a,b in zip(by_op, by_op[14:])])
        if name in ('rootbit', 'initialized'):
            results[name]['wins_ties_losses'] = [
                sum((a>b)-(a<b) == sign for a,b in zip(values,best)) for sign in [-1,0,1]]
    return results


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1])), indent=2))

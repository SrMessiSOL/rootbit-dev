"""Cross-check the archived summaries and receipt indexes without running ELFs."""
from pathlib import Path
import argparse
import hashlib
import csv
import re
from math import isclose

ROOT = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path):
    with path.open(newline='') as f:
        return list(csv.reader(f))


def verify(profile, receipt, seed_file, count):
    base = ROOT / ('Rootbit-replay37-r17-' + profile)
    summary = rows(base.with_suffix('.csv'))[1:]
    header, *ops = rows(Path(str(base)+'-ops.csv'))
    names = [row[0] for row in summary]
    require(len(summary) == len(set(names)) == 12 and names[0] == 'rootbit', 'participants')
    require(header == ['Operation',*names,'wins','ties','losses'], 'columns')
    require(len(ops) == len({r[0] for r in ops}) == 14, 'operations')
    seeds = (ROOT/seed_file).read_text().split()
    require(len(seeds) == len(set(seeds)) == count+1, 'seed list')
    pending = {(s,n):row[-1] for s in seeds[:-1] for n,row in zip(names,summary)}
    for line in (ROOT/receipt).read_text().splitlines():
        seed,name,elf,result = line.split()
        require(pending.pop((seed,name),None) == elf, 'unexpected receipt')
        require(all(re.fullmatch('[0-9a-f]{64}',h) for h in (elf,result)), 'digest format')
    require(not pending, 'missing receipts')
    for idx,row in enumerate(summary,1):
        require(isclose(sum(float(op[idx]) for op in ops)/14,float(row[1]),rel_tol=1e-12),'mean')
    for op in ops:
        totals = list(map(int,op[-3:]))
        require(len(op)==len(header) and min(totals)>=0 and sum(totals)==10000*count,'counts')
    wins = sum(float(op[1])<min(map(float,op[2:-3])) for op in ops)
    print(profile, wins, 'strict mean wins', [sum(int(op[i]) for op in ops) for i in (-3,-2,-1)])
    return [(row[0], int(row[4]), row[5]) for row in summary]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, help='Check a rebuilt Rootbit ELF against both datasets')
    args = parser.parse_args()
    control = verify('control','run-control.log','allseeds',10)
    main = verify('direct','run-third.log','allseeds',10)
    reserve = verify('direct-reserve','reserve.log','reserve-seeds',3)
    require(main == reserve and main[1:] == control[1:], 'different ELF cohort')
    require(set((ROOT/'allseeds').read_text().split()).isdisjoint(
        (ROOT/'reserve-seeds').read_text().split()),'repeated seeds')

    if args.candidate is not None:
        _, size, digest = main[0]
        with args.candidate.open('rb') as stream:
            data = stream.read(size + 1)
        require(len(data) == size, 'candidate ELF size mismatch')
        require(hashlib.sha256(data).hexdigest() == digest, 'candidate ELF digest mismatch')
        print('Verified candidate', size, digest)

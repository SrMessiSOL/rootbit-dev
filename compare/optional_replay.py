"""Offline reproduction of one pinned financial benchmark. Writes no receipts."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

OPS, COUNT = (14, 10000)
LIMIT = OPS * COUNT
HEADER = ['impl', 'group', 'operation', 'case', 'cu', 'bytes']


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_rows(path, size):
    with path.open(encoding='ascii', newline='') as stream:
        rows = csv.reader(stream, strict=True)
        require(next(rows, None) == HEADER, 'receipt schema')
        for i in range(LIMIT):
            op, case = divmod(i, COUNT)
            row = next(rows, [])
            require(len(row) == 6 and row[:4] == ['rootbit','full',str(op+1),str(case)],
                    f'identity or order mismatch at {i}')
            require(row[4].isdecimal() and 0 < int(row[4]) < 2**64 and row[5] == str(size),
                    f'measurement mismatch at {i}')
        require(next(rows, None) is None, 'extra rows')


def pinned(path, expected):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, 'digest mismatch')


def replay(runner, program, inputs, pins):
    # The reference harness calls its full-kernel ABI "rootbit".
    # Participant identity is bound to the ELF digest, never this ABI label.
    require(len(pins) == 4, 'expected four trusted hashes')
    require(os.geteuid() != 0, 'use an unprivileged account')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'guest'
        elf = root / 'bin/rootbit/full.so'
        elf.parent.mkdir(parents=True)
        for source, dest, sha in zip((runner,program,inputs),
                                     (root/'decisions',elf,root/'full.csv'), pins[:3]):
            shutil.copyfile(source, dest)
            pinned(dest, sha)
        (root/'decisions').chmod(0o500)
        libs = ['/lib64/ld-linux-x86-64.so.2']
        libs.extend('/lib/x86_64-linux-gnu/' + x for x in ('libgcc_s.so.1','libm.so.6','libc.so.6'))
        for lib in libs:
            target = root / lib[1:]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(lib, target)
        out = Path(tmp) / 'candidate.csv'
        with out.open('xb') as stdout:
            subprocess.run(['/usr/bin/unshare','-Urn','/usr/sbin/chroot',str(root),
                            '/decisions','--full','rootbit'], stdin=subprocess.DEVNULL,
                           stdout=stdout, env={'RAYON_NUM_THREADS':'1'}, timeout=600, check=True)
        verify_rows(out, elf.stat().st_size)
        pinned(out, pins[3])
        return LIMIT


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('runner','program','inputs'):
        parser.add_argument(key, type=Path)
    parser.add_argument('pins', nargs=4, help='trusted SHA-256 for runner, ELF, inputs, output in order')
    args = parser.parse_args()
    print('Rows matched', replay(args.runner, args.program, args.inputs, args.pins))

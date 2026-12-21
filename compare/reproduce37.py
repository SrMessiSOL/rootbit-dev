"""Replay a verified receipt directory using locally supplied, pinned Linux runners."""
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import tempfile
from replay37 import digest, require, verify

RUNNERS = {
    'decisions': '2d7b370bb4810c57197d2ef94ccd09c902501b221d8eee277395feeb63c3d320',
    'rejections': '9dbfa882bedbe325a3769621bca9bdf78346616cc4c6cbaf10c094ca7beaf0e2',
}
LIBS = ['/lib64/ld-linux-x86-64.so.2'] + [
    '/lib/x86_64-linux-gnu/' + lib for lib in ('libgcc_s.so.1', 'libm.so.6', 'libc.so.6')]


def run(args, data, name):
    invalid = name == 'rootbit-bad'
    impl = 'rootbit' if invalid or name == 'crust' else name
    runner = 'rejections' if invalid else 'decisions'
    inputs = 'bad.csv' if invalid else 'full.csv'
    entry = data['results'][name]
    source = args.receipts/'candidate.so' if name.startswith('rootbit') else args.peers/(name+'.so')
    elf = 'bin/' + impl + ('/kernels.so' if name == 'rattle' else '/full.so')
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as output:
        base = Path(tmp)
        for lib in LIBS:
            dest = base/lib[1:]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(lib, dest)
        (base/elf).parent.mkdir(parents=True)
        shutil.copy(source, base/elf)
        shutil.copy(args.runners/runner, base/runner)
        shutil.copy(args.receipts/str(data['seed'])/inputs, base/inputs)
        require(digest(base/runner) == RUNNERS[runner], runner)
        require(digest(base/elf) == entry['elf'], name)
        require(digest(base/inputs) == data['invalid_inputs' if invalid else 'inputs'], inputs)
        params = [elf, inputs] if invalid else ['--full', impl]
        result = Path(output)/'output.csv'
        with result.open('wb') as stream:
            subprocess.run(['unshare','-Urn','chroot',tmp,'/'+runner,*params],
                           stdin=subprocess.DEVNULL, stdout=stream, check=True,
                           env={'PATH':'/usr/sbin:/usr/bin:/bin','RAYON_NUM_THREADS':'1'})
        require(digest(result) == entry['results'], name+' replay mismatch')
        print('Matched', name, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ('receipts', 'runners', 'peers'):
        parser.add_argument(path, type=Path)
    parser.add_argument('--only-rootbit', action='store_true')
    args = parser.parse_args()
    verify(args.receipts)
    data, = json.loads((args.receipts/'results.json').read_text())
    for name in data['results']:
        if not args.only_rootbit or name.startswith('rootbit'):
            run(args, data, name)

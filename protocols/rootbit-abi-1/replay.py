"""Produce deterministic ABI receipts or check a peer's data-only receipt."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from check import load, encode, require, HERE, ROOT, unique

PIN = '5e0403671df2250ee5ce96f05740bb9e0979e336c6e620519879ed81519c522b'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def vectors(doc):
    names = [a['name'] for a in doc['accounts']]
    keys = {name:bytes([i+1]*32).hex() for i,name in enumerate(names)}
    metas = [[a['name'], keys[a['name']], a['signer'], a['writable']] for a in doc['accounts']]
    rows = []
    for amount in (0,1,2**53-1,2**53,2**53+1,0x1122334455667788,2**63,2**64-1):
        for bump in (0,127,128,255):
            args = dict(amount=str(amount),bump=bump,owner='42'*32)
            wire = encode(doc,args)
            require(wire==(amount.to_bytes(8,'little')+bytes([bump])+b'B'*32).hex())
            rows.append(dict(args=args,wire=wire,metas=metas))
    return dict(profile=doc['format'],manifest=PIN,errors=doc['errors'],cases=rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--peer',type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        for fmt in ('idl','mjs'):
            subprocess.run([sys.executable,'-ESB',str(ROOT/'rootbit.py'),str(HERE/'vault.root'),
                            '--emit',fmt,'-o',str(path/('client.'+fmt))],check=True,stdout=sys.stderr)
        manifest=path/'client.idl'
        require(hashlib.sha256(manifest.read_bytes()).hexdigest()==PIN)
        expected=vectors(load(manifest))
        response=subprocess.run(['node',str(HERE/'replay.mjs'),str(path/'client.mjs')],
                                input=canonical(expected),text=True,check=True,capture_output=True)
        require(canonical(json.loads(response.stdout,object_pairs_hook=unique))==canonical(expected))
        if args.peer:
            require(args.peer.stat().st_size<=131072)
            require(canonical(load(args.peer))==canonical(expected))
        print(canonical(expected))


if __name__=='__main__':
    main()

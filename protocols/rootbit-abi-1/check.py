"""Check the pinned native profile fixture. Requires jsonschema >=3.2."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft7Validator, ValidationError

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIDTH = {'u8': 1, 'u64': 8, 'pubkey': 32}


def require(ok):
    if not ok:
        raise ValueError('invalid native instruction fixture')


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def load(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)


def validate(doc):
    Draft7Validator(load(HERE/"schema.json")).validate(doc)
    require(all(a.get("size") is None or type(a["size"]) is int for a in doc["accounts"]))
    codes = list(doc.get('errors', {}).values())
    require(all(type(c) is int for c in codes) and len(codes) == len(set(codes)))
    for group in ('accounts', 'inputs'):
        require(len({x['name'] for x in doc[group]}) == len(doc[group]))
    for a in doc['accounts']:
        fields = a.get('fields', [])
        require(len({field['name'] for field in fields}) == len(fields))
        end = 0
        for field in sorted(fields, key=lambda f: f['offset']):
            require(field['name'] not in ('owner','key'))
            require(type(field['offset']) is int and end <= field['offset'])
            end = field['offset'] + WIDTH[field['type']]
        if fields:
            require(type(a.get('size')) is int and end <= a['size'])
        else:
            require(a.get('size') in (None,0))
        if 'flags' in a:
            require(('mut' in a['flags']) == a['writable'])
            require(('signer' in a['flags']) == a['signer'])
    end = 0
    require(type(doc['instructionBytes']) is int)
    for f in sorted(doc['inputs'], key=lambda f: f['offset']):
        require(type(f['offset']) is int and end <= f['offset'])
        end = f['offset'] + WIDTH[f['type']]
        require(end <= doc['instructionBytes'])


def encode(doc, args):
    validate(doc)
    data = bytearray(doc['instructionBytes'])
    for f in doc['inputs']:
        k, t, i = f['name'], f['type'], f['offset']
        require(k in args)
        val = args[k]
        if t == 'pubkey':
            require(isinstance(val,str) and re.fullmatch('[0-9a-f]{64}',val))
            raw = bytes.fromhex(val)
        else:
            if t == 'u64':
                require(isinstance(val,str) and re.fullmatch('0|[1-9][0-9]{0,19}',val))
                val = int(val)
            require(type(val) is int and 0 <= val < 1 << (WIDTH[t]*8))
            raw = val.to_bytes(WIDTH[t],'little')
        data[i:i+len(raw)] = raw
    return data.hex()


def reject(fn):
    try:
        fn()
    except (ValidationError, ValueError):
        return
    raise AssertionError('unexpected acceptance')


def main():
    options = argparse.ArgumentParser()
    options.add_argument('--client', action='store_true')
    args = options.parse_args()
    doc = load(HERE/'transfer.idl.json')
    v = load(HERE/'vectors.json')
    require(encode(doc, v['args']) == v['wire'])
    require([[a['name'],a['signer'],a['writable']] for a in doc['accounts']] == v['metas'])
    require(doc['errors'] == v['errors'])
    for change in ({'nonce': -1}, {'nonce': 256}, {'nonce': True},
                   {'quantity': '18446744073709551616'}, {'quantity': '01'},
                   {'recipient':'ab'*31}, {'recipient':'ab'*33}):
        reject(lambda: encode(doc,v['args'] | change))
    reject(lambda: encode(doc,{}))
    fs = doc['inputs']
    for change in ({'format':'other'}, {'errors':{'X':1}}, {'errors':{'X':16,'Y':16}},
                   {'inputs':[fs[0],fs[0]]}, {'instructionBytes':40},
                   {'inputs':[fs[0],fs[1] | {'offset':7}]},
                   {'accounts':[doc['accounts'][0] | {'signer':False}]}):
        reject(lambda: validate(doc | change))
    sparse = doc | {'inputs':[fs[1]], 'instructionBytes':10}
    require(encode(sparse,{'nonce':255}) == '00'*8+'ff00')
    with tempfile.TemporaryDirectory() as tmp:
        for fmt in (['idl','mjs'] if args.client else ['idl']):
            out = Path(tmp)/('generated.'+fmt)
            subprocess.run([sys.executable,'-ESB',str(ROOT/'rootbit.py'),
                            str(HERE/'transfer.root'),'--emit',fmt,'-o',str(out)],check=True)
            if fmt == 'idl':
                require(load(out) == doc)
            else:
                subprocess.run(['node',str(HERE/'check.mjs'),str(out)],check=True)
    print('Native profile checks passed')


if __name__ == '__main__':
    schema = load(HERE/'schema.json')
    Draft7Validator.check_schema(schema)
    main()

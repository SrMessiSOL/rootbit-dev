"""Run directly with Python, using only the local receipt."""
import json
import tempfile
import unittest
from jsonschema import Draft7Validator
from pathlib import Path
from replay import canonical, load, require, HERE


class Peer(unittest.TestCase):
    def test_changes(self):
        expected = load(HERE/'receipt.json')
        for path,value in [(('cases',0,'metas',0,2),1),
                           (('cases',0,'metas',1,3),True),
                           (('cases',0,'wire'),'00'),
                           (('errors','invalid_amount'),6018)]:
            actual=json.loads(canonical(expected))
            target=actual
            for part in path[:-1]:
                target=target[part]
            target[path[-1]]=value
            with self.assertRaises(ValueError):
                require(canonical(actual)==canonical(expected))

    def test_receipt_schema(self):
        schema = load(HERE/'receipt.schema.json')
        Draft7Validator.check_schema(schema)
        validator = Draft7Validator(schema)
        expected = load(HERE/'receipt.json')
        validator.validate(expected)
        mutations = [
            lambda x: x['cases'].pop(),
            lambda x: x['cases'][0].update(wire='00'),
            lambda x: x['cases'][0]['metas'][0].__setitem__(2, 1),
            lambda x: x['errors'].update(unauthorized=6000),
            lambda x: x['cases'][0]['args'].update(amount=1),
            lambda x: x['cases'][0]['args'].update(bump=256),
            lambda x: x.update(extra=True),
            lambda x: x['cases'].__setitem__(1, x['cases'][0]),
        ]
        for i, mutate in enumerate(mutations):
            with self.subTest(mutation=i):
                actual = json.loads(canonical(expected))
                mutate(actual)
                self.assertFalse(validator.is_valid(actual))

    def test_peer_inputs(self):
        expected = load(HERE/'receipt.json')
        inputs = load(HERE/'peer-inputs.json')
        self.assertEqual(set(inputs), {'profile', 'manifest', 'accounts', 'cases'})
        self.assertEqual(inputs['profile'], expected['profile'])
        self.assertEqual(inputs['manifest'], expected['manifest'])
        self.assertEqual(inputs['cases'], [c['args'] for c in expected['cases']])
        self.assertEqual(inputs['accounts'], [dict(name=m[0], key=m[1]) for m in expected['cases'][0]['metas']])
        self.assertEqual(len({canonical(c) for c in inputs['cases']}), 32)

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'peer.json'
            path.write_text('{"wire":"01","wire":"02"}')
            with self.assertRaises(ValueError):
                load(path)


if __name__=='__main__':
    unittest.main()

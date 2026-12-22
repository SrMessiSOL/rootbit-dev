"""Run directly with Python, using only the local receipt."""
import json
import tempfile
import unittest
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

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'peer.json'
            path.write_text('{"wire":"01","wire":"02"}')
            with self.assertRaises(ValueError):
                load(path)


if __name__=='__main__':
    unittest.main()

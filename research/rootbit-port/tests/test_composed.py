import unittest
from pathlib import Path
import tempfile
from portcli.cli import inspect
from portcli.typed_ir import Resolver
from portcli.parser import inventory,Unsupported
from portcli.reference import run
from portcli.types import encode

ROOT=Path(__file__).resolve().parents[1]
class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.source=(ROOT/"fixtures/generic/composed.rs").read_text()
        self.r=Resolver(inventory(self.source)[0],self.source)
    def check_value(self,name,args,expected):
        self.assertEqual(run(*self.r.resolve(name),args),expected,name)
    def test_calls_records_and_argument_order(self):
        self.check_value("guarded_total",(((10,3),1,2),13),(0,1))
        self.check_value("guarded_total",((((1<<128)-1,3),0,2),0),(0,0))
        self.check_value("update_pair",((10,3),5),(0,(15,0)))
        self.check_value("eager_call",((1<<64)-1,1),(201,0))
        self.check_value("combine_split",(100,9),(0,12))
        self.check_value("snapshot_with_epoch",(((1,2),1,65535),1),(0,((1,2),1,65535)))
    def test_option_result_and_enum(self):
        self.check_value("optional_increment",(((1<<128)-1,1),0),(0,(0,0)))
        self.check_value("unpack_optional",(20,0),(0,(0,0)))
        self.check_value("unpack_optional",(20,3),(0,(1,8)))
        self.check_value("transition_direction",(2,),(0,0))
        self.check_value("adjusted_snapshot",(((5,3),1,2),2,10),(0,(0,(0,0),1)))
        self.check_value("adjusted_snapshot",(((5,3),1,2),0,10),(0,(1,(15,3),0)))
        self.check_value("adjusted_snapshot",((((1<<128)-1,3),1,2),0,1),(0,(0,(0,0),0)))
    def test_reject_recursive_or_ambiguous(self):
        for src in ("fn a(v:u64)->u64{a(v)}",
                    "fn a(v:u64)->u64{b(v)} fn b(v:u64)->u64{a(v)}",
                    "fn a(v:u64)->u64{v} fn a(v:u64)->u64{v}"):
            r=Resolver(inventory(src)[0],src)
            with self.assertRaises(Unsupported):r.resolve("a")
    def test_match_requires_exhaustiveness(self):
        src="enum E{ A,B } fn f(v:E)->u64{match v { E::A => 0 }}"
        r=Resolver(inventory(src)[0],src)
        with self.assertRaises(Unsupported):r.resolve("f")
    def test_pinned_adapter_cannot_activate_by_name(self):
        src="struct U256 { limb:u64 } fn div_rem_u256(a:U256,b:U256)->(U256,U256){(a,b)}"
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"wide_math.rs";p.write_text(src)
            r,_=inspect(p);f=r["functions"][0]
            self.assertEqual(f["translation_kind"],"source")
            self.assertFalse(r["files"][0]["wide_adapter_bound"])
    def test_explicit_module_linking(self):
        r,typed=inspect(ROOT/"fixtures/generic/modules")
        self.assertEqual(r["translated"],2)
        self.assertEqual(r["blocked"],0)
        item=next(v for v in typed.values() if v[0]["function"]=="scaled_units")
        self.assertEqual(item[0]["calls"],["crate::arithmetic::bounded_units"])
        self.assertEqual(run(item[1],item[2],item[3],(100000,)),(0,(1,100001)))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"lib.rs").write_text("mod a; mod b;")
            (p/"a.rs").write_text("fn private(v:u64)->u64{v}")
            (p/"b.rs").write_text("use crate::a::private; fn caller(v:u64)->u64{private(v)}")
            r,_=inspect(p);self.assertEqual(r["blocked"],1)
    def test_composed_scan(self):
        r,_=inspect(ROOT/"fixtures/generic/composed.rs")
        self.assertEqual(r["blocked"],0)
        self.assertEqual(r["translated"],20)
        self.assertFalse(r["complete"]) # never claim whole Rust item coverage
        item=next(x for x in r["functions"] if x["function"]=="guarded_total")
        self.assertEqual(item["calls"],["checked_total","pair_total"])

if __name__=="__main__":unittest.main()

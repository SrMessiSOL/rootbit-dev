"""Finite value state, explicit exclusive local borrows, and signed limb boundaries."""
import unittest
from pathlib import Path
from portcli.parser import inventory,Unsupported
from portcli.typed_ir import Resolver
from portcli.reference import run,percolator_math
from portcli.lower import lower

ROOT=Path(__file__).resolve().parents[1]
class StateTests(unittest.TestCase):
    def resolver(self,source,wide=False):
        return Resolver(inventory(source)[0],source,wide=wide)
    def test_state_method_and_copy_semantics(self):
        r=self.resolver((ROOT/"fixtures/generic/state.rs").read_text())
        old=((10,20,30,40),5)
        self.assertEqual(run(*r.resolve("method_transition"),(old,2,99,1)),(0,(((10,20,99,40),6),30)))
        self.assertEqual(run(*r.resolve("copy_before_write"),(old[0],0,0)),(0,(old[0],(0,20,30,40))))
        self.assertEqual(run(*r.resolve("array_fold"),(old[0],4)),(0,104))
        self.assertEqual(run(*r.resolve("bounded_while"),(old[0],30)),(0,1))
        self.assertEqual(run(*r.resolve("bounded_while"),(old[0],31)),(0,0))
        self.assertEqual(run(*r.resolve("shift_bits"),(0x123456789abcdef0,32)),(0,(0x9abcdef000000000,0x12345678)))
        self.assertEqual(run(*r.resolve("shift_bits"),(1,64))[0],204)
        self.assertEqual(run(*r.resolve("copy_before_write"),(old[0],4,1))[0],204)
    def test_exclusive_borrow_and_result_propagation(self):
        src="""enum E { Invalid }
        fn set(a:&mut [u64;2],i:usize,v:u64)->Result<(),E>{
            if i>=2 {return Err(E::Invalid);}
            a[i]=v; Ok(())
        }
        fn step(mut a:[u64;2],i:usize,v:u64)->Result<[u64;2],E>{
            set(&mut a,i,v)?; Ok(a)
        }"""
        r=self.resolver(src)
        self.assertEqual(run(*r.resolve("step"),((11,22),1,33)),(0,(1,(11,33),0)))
        self.assertEqual(run(*r.resolve("step"),((11,22),3,33)),(0,(0,(0,0),0)))
        with self.assertRaises(Unsupported):r.resolve("set")
    def test_reject_unbounded_or_aliased(self):
        for src in ("fn f(a:[u64;2],n:usize)->u64{let mut x=0u64;for i in 0usize..n{x=a[i];}x}",
                    "fn f(a:[u64;2])->u64{let mut x=0u64;for i in 0usize..17{x=a[i];}x}",
                    "fn f(a:[u64;2])->u64{let mut i:usize=0;while i<2{i+=2;}a[0]}",
                    "fn f(a:[u64;2])->u64{a[0]=1;a[0]}",
                    "struct P { v:u64 } impl P {fn write(&mut self,v:u64)->u64{self.v=v;v}} fn f(p:P,v:u64)->u64{p.write(v)}",
                    "enum E{ A } fn g(x:&mut u64,y:u64)->Result<(),E>{x=y;Ok(())} fn f(mut x:u64)->Result<u64,E>{g(&mut x,x)?;Ok(x)}"):
            with self.subTest(source=src),self.assertRaises(Unsupported):self.resolver(src).resolve("f")
    def test_signed_i256_boundaries(self):
        r=self.resolver("""fn add(a:I256,b:I256)->Option<I256>{a.checked_add(b)}
        fn sub(a:I256,b:I256)->Option<I256>{a.checked_sub(b)}
        fn sign(a:i128)->I256{I256::from_i128(a)}
        fn neg(a:I256)->Option<I256>{a.checked_neg()}""",wide=True)
        lo,hi=-(1<<255),(1<<255)-1
        for name,args,exp in (("add",(hi,1),(0,0)),("add",(lo,-1),(0,0)),("add",(lo,1),(1,lo+1)),("sub",(lo,lo),(1,0)),("sub",(0,lo),(0,0)),("neg",(lo,),(0,0)),("neg",(-1,),(1,1)),("sign",(-(1<<127),),-(1<<127))):
            self.assertEqual(run(*r.resolve(name),args),(0,exp))
            lower(name,*r.resolve(name))
    def test_exact_pinned_contract_examples(self):
        self.assertEqual(percolator_math("floor_div_signed_conservative",(-7,3)),(0,-3))
        self.assertEqual(percolator_math("floor_div_signed_conservative",(-(1<<255),1)),(201,0))
        self.assertEqual(percolator_math("liquidation_remaining_active_bitmap_after_close",((15,),2,5,5)),(0,(1,(11,),0)))
        self.assertEqual(percolator_math("liquidation_remaining_active_bitmap_after_close",((15,),2,4,5)),(0,(1,(15,),0)))

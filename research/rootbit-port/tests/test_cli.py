"""Unit coverage for fail-closed analysis and truly name-independent lowering."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from portcli.cli import inspect
from portcli.parser import inventory,lex,parse,Unsupported
from portcli.typed_ir import type_function
from portcli.lower import lower
from portcli.reference import run

def typed(text):
    f=inventory(text)[0][0]
    p=parse(f);params,ret,body=type_function(p)
    return p.name,params,ret,body

class Tests(unittest.TestCase):
    def test_exact_lower_renamed(self):
        params=[]
        for n in ("alpha","renamed_operation"):
            name,args,ret,body=typed(f"pub fn {n}(a:u128,b:u128)->u128 {{ a.checked_mul(b).expect(\"overflow\") }}")
            src=lower(name,args,ret,body)
            self.assertIn("else 201",src)
            params.append(src.replace(f"program port_{n}","program name"))
        self.assertEqual(params[0],params[1])
    def test_unsigned_signed_and_bool(self):
        text=(ROOT/"fixtures/generic/scalars.rs").read_text()
        fs=inventory(text)[0]
        typed_funcs={}
        for f in fs:
            p=parse(f);typed_funcs[f.name]=type_function(p)
        vectors=[
            ("accumulated_balance",(2,5),(0,7)),
            ("accumulated_balance",((1<<128)-1,1),(201,0)),
            ("checked_difference",(0,1),(202,0)),
            ("conservative_ratio",(10,3),(0,4)),
            ("safe_short_circuit",(10,0),(0,0)),
            ("safe_short_circuit",(10,3),(0,1)),
            ("generic_fallback",((1<<64)-1,2),(0,(1<<64)-1)),
            ("signed_magnitude",(-(1<<127),),(0,1<<127)),
            ("signed_negation",(-(1<<127),),(201,0)),
            ("narrowed",((1<<64)+12,),(0,12)),
            ("conditional_return",((1<<64)-1,1),(0,(1<<64)-1)),
            ("conditional_return",((1<<64)-1,0),(201,0)),
        ]
        for name,args,e in vectors:self.assertEqual(run(*typed_funcs[name],args),e,name)
    def test_unsupported_constructs(self):
        examples=[
            'fn x(a:usize)->usize{ a }',
            'fn x(a:u128)->u128{ let x = a; x = a; x }',
            'fn x(a:u128)->u128{ foo(a) }',
            'fn x(a:u128)->u128{ while true {} a }',
            'unsafe fn x(a:u128)->u128{ a }',
            'extern "C" fn x(a:u128)->u128{ a }',
            '#[cfg(feature="special")] fn x(a:u128)->u128{a}',
            '#[allow_custom] fn x(a:u128)->u128{a}',
            'fn x(a:i128,b:i128)->i128{a+b}',
            'fn x(a:u64,b:u128)->u128{a+b}',
            'fn x(a:u64)->u64{let z=1; a+z}',
        ]
        for text in examples:
            with self.subTest(text=text),self.assertRaises(Unsupported):typed(text)
    def test_lexical_boundaries(self):
        text='/* outer /* fn nope(){} */ end */\nconst A:&str = r#"fn not_a_function() {}"#;\nfn yes(a:u64)->u64{a}\nimpl Type { fn nested(){} }'
        fs,nested,un=inventory(text)
        self.assertEqual([f.name for f in fs],["yes"]);self.assertEqual(nested,1);self.assertGreater(un,0)
        with self.assertRaises(Unsupported):lex("/* not closed")
    def test_no_overwrite_and_complete_gate(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);source=root/"x.rs";source.write_text("fn a(x:u64)->u64{x}\nfn b(x:u64)->u64{foo(x)}")
            dest=root/"out"
            cmd=[sys.executable,str(ROOT/"rootbit-port"),"translate",str(source),"--out",str(dest)]
            p=subprocess.run(cmd+["--require-complete"],capture_output=True,text=True)
            self.assertEqual(p.returncode,2);self.assertFalse(dest.exists())
            p=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
            before=(dest/"port-manifest.json").read_bytes()
            p=subprocess.run(cmd,capture_output=True,text=True);self.assertNotEqual(p.returncode,0)
            self.assertEqual(before,(dest/"port-manifest.json").read_bytes())
    def test_pure_file_complete(self):
        r,_=inspect(ROOT/"fixtures/generic/scalars.rs")
        self.assertTrue(r["complete"]);self.assertEqual(r["translated"],9)

if __name__=="__main__":unittest.main()

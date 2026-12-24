// Local JSON-lines request/reply bridge for chained *synthetic* fixture tests.
// The same pinned WASM and ELF hashes are verified before each process starts.
const fs=require("node:fs"),vm=require("node:vm"),crypto=require("node:crypto"),path=require("node:path"),readline=require("node:readline");
const [svmDir,elfDir]=process.argv.slice(2);
if(!svmDir||!elfDir)throw Error("usage: node litesvm_bridge.cjs SVM_DIR ELF_DIR");
const pins={"litesvm.js":"f89c11b0c1f4513a5ecc2758683e77e2bb1c45e6c4a3a2955f9d47f383a86211",
"litesvm_bg.wasm":"b3a9c3a8c4afa499d354e66941b73e50e96960ecfea9bbcc204cc688d9b76e78"};
const hash=b=>crypto.createHash("sha256").update(b).digest("hex");
for(const [f,h]of Object.entries(pins))if(hash(fs.readFileSync(path.join(svmDir,f)))!==h)throw Error("runtime hash mismatch");
const manifest=JSON.parse(fs.readFileSync(path.join(elfDir,"manifest.json"),"utf8"));
const elfs={};
for(const[k,m]of Object.entries(manifest.kernels)){
 if(!/^[a-z0-9_]+$/.test(k))throw Error("invalid manifest key");
 const b=fs.readFileSync(path.join(elfDir,k+".so"));if(hash(b)!==m.sha256)throw Error("ELF hash mismatch");elfs[k]=b;
}
const api=vm.runInThisContext(fs.readFileSync(path.join(svmDir,"litesvm.js"),"utf8")+"\nwasm_bindgen");
api.initSync({module:fs.readFileSync(path.join(svmDir,"litesvm_bg.wasm"))});
(async()=>{
 for await(const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})){
  if(!line)continue;
  const r=JSON.parse(line);
  try{
   if(!Object.hasOwn(elfs,r.kernel))throw Error("unknown kernel");
   const out=JSON.parse(api.measure(elfs[r.kernel],Buffer.from(r.data,"hex"),Buffer.from(r.accounts,"hex")));
   console.log(JSON.stringify({ok:true,cu:out.cu,writes:out.writes.map(w=>w===null?null:Buffer.from(w).toString("hex"))}));
  }catch(e){console.log(JSON.stringify({ok:false,error:String(e)}));}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});

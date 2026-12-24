// Execute the verified Rootbit Playground LiteSVM WebAssembly locally.
// No RPC, real wallet, deployment, internet access, or signature verification.
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const crypto = require("node:crypto");
const readline = require("node:readline");
const PIN = {
  "litesvm.js":"f89c11b0c1f4513a5ecc2758683e77e2bb1c45e6c4a3a2955f9d47f383a86211",
  "litesvm_bg.wasm":"b3a9c3a8c4afa499d354e66941b73e50e96960ecfea9bbcc204cc688d9b76e78"
};
const hash = (b)=>crypto.createHash("sha256").update(b).digest("hex");
const [svmDir,elfDir,manifestPath,fixtureFile] = process.argv.slice(2);
if(!svmDir||!elfDir||!manifestPath||!fixtureFile)throw Error("usage: node run_litesvm.cjs SVM_DIR ELF_DIR MANIFEST FIXTURES");
for(const [f,sha] of Object.entries(PIN)){
  if(hash(fs.readFileSync(path.join(svmDir,f)))!==sha)throw Error("pinned LiteSVM file hash mismatch: "+f);
}
const api=vm.runInThisContext(fs.readFileSync(path.join(svmDir,"litesvm.js"),"utf8")+"\nwasm_bindgen");
api.initSync({module:fs.readFileSync(path.join(svmDir,"litesvm_bg.wasm"))});
const manifest=JSON.parse(fs.readFileSync(manifestPath,"utf8"));
const elfs={};
for(const [name,info] of Object.entries(manifest.kernels)){
  if(!/^[a-z0-9_]+$/.test(name))throw Error("invalid kernel name");
  const elf=fs.readFileSync(path.join(elfDir,name+".so"));
  if(hash(elf)!==info.sha256)throw Error("ELF hash mismatch "+name);
  elfs[name]=elf;
}
const kernels={},suites={},failures=[];
let total=0,passed=0;
function metric(k){return kernels[k]??(kernels[k]={passed:0,accepted:0,expected_rejections:{},failed:0,
    elf_bytes:elfs[k].length,elf_sha256:manifest.kernels[k].sha256,cu_min:null,cu_max:null,_sum:0});}
(async ()=>{
  for await(const line of readline.createInterface({input:fs.createReadStream(fixtureFile),crlfDelay:Infinity})){
    if(!line)continue;
    const row=JSON.parse(line); const k=metric(row.kernel);
    suites[row.suite]??={passed:0,failed:0};
    let ok=false;let reason="";
    try{
      const result=JSON.parse(api.measure(elfs[row.kernel],Buffer.from(row.data,"hex"),Buffer.from(row.accounts,"hex")));
      const got=result.writes.map(w=>w===null?null:Buffer.from(w).toString("hex"));
      if(row.status!==0)reason="expected rejection but accepted";
      else if(JSON.stringify(got)!==JSON.stringify(row.writes))reason="writable bytes differ";
      else if(!Number.isSafeInteger(result.cu)||result.cu<=0)reason="invalid runtime CU";
      else{
        ok=true;k.accepted++;k._sum+=result.cu;
        k.cu_min=k.cu_min===null?result.cu:Math.min(k.cu_min,result.cu);
        k.cu_max=k.cu_max===null?result.cu:Math.max(k.cu_max,result.cu);
      }
    }catch(err){
      const expected=`InstructionError(0, Custom(${row.status}))`;
      if(row.status!==0&&String(err)===expected){
        ok=true;
        k.expected_rejections[row.status]=(k.expected_rejections[row.status]??0)+1;
      }else reason=String(err).slice(0,300);
    }
    total++;
    if(ok){passed++;k.passed++;suites[row.suite].passed++;}
    else{
      k.failed++;suites[row.suite].failed++;
      if(failures.length<30)failures.push({suite:row.suite,kernel:row.kernel,index:row.index,expected:row.status,reason});
    }
    if(total%1000===0)console.error(`${total} runtime cases; ${passed} passed`);
  }
  for(const k of Object.values(kernels)){
    k.cu_mean=k.accepted?Math.round(k._sum/k.accepted*1000)/1000:null;
    delete k._sum;
  }
  console.log(JSON.stringify({runtime:"LiteSVM 0.18.1 (pinned Rootbit Playground WASM)",compiler_commit:manifest.compiler_commit,
    wasm_sha256:PIN["litesvm_bg.wasm"],js_sha256:PIN["litesvm.js"],fixture_sha256:hash(fs.readFileSync(fixtureFile)),
    scope:"fresh local unsigned transaction per fixture; exact writable output bytes or custom rejection; rejection post-state not exposed",
    total,passed,failed:total-passed,suites,kernels,failures},null,2));
  if(total!==passed)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1;});

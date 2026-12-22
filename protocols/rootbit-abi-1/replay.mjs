import { pathToFileURL } from 'node:url';
import { readFileSync } from 'node:fs';
const { instruction, abi } = await import(pathToFileURL(process.argv[2]));
const receipt = JSON.parse(readFileSync(0, 'utf8'));
class PublicKey {
  constructor(data) { this.data = data; }
  toBase58() { return this.data.toString('hex'); }
}
class TransactionInstruction { constructor(input) { Object.assign(this,input); } }
const accounts = Object.fromEntries(abi.accounts.map((a,i)=>[a.name,Buffer.alloc(32,i+1)]));
receipt.errors = abi.errors;
receipt.profile = abi.format;
for (const row of receipt.cases) {
  const {amount,bump,owner} = row.args;
  const tx = instruction({ PublicKey, TransactionInstruction },Buffer.alloc(32,17),accounts,
    {amount:BigInt(amount),bump,owner:Buffer.from(owner,'hex')});
  row.wire = tx.data.toString('hex');
  row.metas = tx.keys.map((m,i)=>[abi.accounts[i].name,m.pubkey.data.toString('hex'),m.isSigner,m.isWritable]);
}
console.log(JSON.stringify(receipt));

import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const client = await import(pathToFileURL(process.argv[2]));
const v = JSON.parse(readFileSync(new URL('vectors.json', import.meta.url)));
const args = {...v.args, quantity: BigInt(v.args.quantity), recipient: Buffer.from(v.args.recipient,'hex')};
class PublicKey {
  constructor(value) { this.value = value; }
  toBase58() { return this.value; }
}
class TransactionInstruction { constructor(fields) { Object.assign(this, fields); } }
const accounts = Object.fromEntries(v.metas.map(([name]) => [name,name]));
const build = keys => client.instruction({PublicKey,TransactionInstruction},'test',keys,args);
const tx = build(accounts);
assert.equal(tx.data.toString('hex'),v.wire);
assert.deepEqual(tx.keys.map(k => [k.pubkey.value,k.isSigner,k.isWritable]),v.metas);
assert.throws(() => build({...accounts,payer:accounts.asset}));
for (const [name,code] of Object.entries(v.errors)) assert.equal(client.errorName(code),name);
assert.throws(() => client.encode({...args,quantity:2n**64n}));
assert.throws(() => client.encode({...args,nonce:256}));
assert.throws(() => client.encode({...args,recipient:Buffer.alloc(33)}));

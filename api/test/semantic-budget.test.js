import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {USAGE_SCHEMA,reservation,reserve,searchAllowance,cachedEmbedding,resetEmbeddingCache} from '../src/semantic-budget.js';
function fixture(t) {
 const db=new DatabaseSync(':memory:');db.exec(USAGE_SCHEMA);t.after(()=>db.close());
 const binding={prepare(sql){return{bind(...args){return{first:async()=>db.prepare(sql).get(...args)||null};}};}};
 return{db,binding};
}
test('atomic reservations cannot overshoot under competing requests and reset by UTC day',async t=>{
 const {db,binding}=fixture(t);
 const calls=await Promise.all(Array.from({length:100},()=>reserve(binding,'search','2026-12-07',1,10)));
 assert.equal(calls.filter(Boolean).length,10);
 assert.equal(db.prepare('SELECT used FROM semantic_usage').get().used,10);
 assert.equal(await reserve(binding,'search','2026-12-08',1,10),true);
 assert.equal(USAGE_SCHEMA.trim(),readFileSync(new URL('../migrations/0003_semantic_usage.sql',import.meta.url),'utf8').trim());
});
test('client throttle, daily allowance, long query and DB failure all deny paid calls',async t=>{
 const {db,binding}=fixture(t);const env={DB:binding};const now=new Date('2026-12-07T12:00:00Z');
 const req=new Request('https://api.test/search',{headers:{'CF-Connecting-IP':'192.0.2.1'}});
 for(let i=0;i<20;i++)assert.equal(await searchAllowance(env,req,'graph',now),null);
 assert.equal(await searchAllowance(env,req,'graph',now),'client-search-limit');
 assert.equal(await searchAllowance(env,req,'graph',new Date('2026-12-07T12:01:00Z')),null);
 db.prepare("UPDATE semantic_usage SET used=1000 WHERE scope='search'").run();
 assert.equal(await searchAllowance(env,req,'graph',now),'daily-search-limit');
 assert.equal(await searchAllowance(env,req,'x'.repeat(513),now),'query-too-long');
 assert.equal(await searchAllowance({},req,'graph',now),'usage-budget-unavailable');
 assert.equal(await searchAllowance({DB:{prepare(){throw Error('down');}}},req,'graph',now),'usage-budget-unavailable');
 assert.ok(!JSON.stringify(db.prepare('SELECT * FROM semantic_usage').all()).includes('192.0.2.1'));
});
test('text reservations charge the entire attempted batch and fail without partial credit',async t=>{
 const {db,binding}=fixture(t);
 assert.equal(await reserve(binding,'seed-texts','2026-12-07',4900,5000),true);
 assert.equal(await reserve(binding,'seed-texts','2026-12-07',101,5000),false);
 assert.equal(await reserve(binding,'seed-texts','2026-12-07',100,5000),true);
 assert.equal(await reserve(binding,'seed-texts','2026-12-07',1,5000),false);
 assert.throws(()=>reservation('x','day',-1,5000));
 assert.equal(db.prepare('SELECT used FROM semantic_usage').get().used,5000);
});
test('embedding cache reuses identical queries, separates models, expires and never caches failures',async()=>{
 resetEmbeddingCache();let loads=0;const load=async()=>[++loads];
 assert.deepEqual(await cachedEmbedding('base','graph',load,0),[1]);
 assert.deepEqual(await cachedEmbedding('base','graph',load,1),[1]);
 assert.deepEqual(await cachedEmbedding('small','graph',load,1),[2]);
 assert.deepEqual(await cachedEmbedding('base','graph',load,300001),[3]);
 await assert.rejects(cachedEmbedding('base','failure',async()=>{throw Error('bad');}));
 assert.deepEqual(await cachedEmbedding('base','failure',load),[4]);
});

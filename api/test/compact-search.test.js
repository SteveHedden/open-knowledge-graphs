import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import worker,{resetCatalogCache} from '../src/index.js';
import {buildApiSearch} from '../../scripts/build-api-search.mjs';
import {matchesTextQuery} from '../src/semantic.js';

function fixture(t) {
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'okg-index-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  fs.mkdirSync(path.join(root,'data'));
  const items=Array.from({length:180},(_,n)=>({title:`Resource ${n}`,aliases:[`alias${n}`],description:n%2?'RDF knowledge graph':'ontology',
    wikidataId:`https://www.wikidata.org/wiki/Q${n+1}`,canonicalUrl:`https://okg.test/resource/${n}/`,categories:['Healthcare'],
    sharedTags:{tools:[{id:'tool:rdf',label:'RDF'}],domains:[{id:'domain:health',label:'Healthcare'}]},
    relatedTools:[{title:'Related ontology',reason:{sources:[{quote:'Evidence retained'}]}}],detailStatements:[{value:'Preserve complete metadata'}]}));
  for (const [name,rows] of [['ontologies',items],['software',[]]]) fs.writeFileSync(path.join(root,`data/${name}.json`),JSON.stringify({items:rows}));
  buildApiSearch(root);
  fs.writeFileSync(path.join(root,'data/tag-vocabularies.json'),JSON.stringify({terms:[{id:'domain:health',label:'Healthcare',dimension:'domains'},{id:'tool:rdf',label:'RDF',dimension:'tools'}]}));
  const files=['data/ontologies.json','data/software.json','data/tag-vocabularies.json',...fs.readdirSync(path.join(root,'data/api-search')).map(f=>`data/api-search/${f}`)];
  const manifest={generationId:'G1',counts:{records:{resources:items.length,software:0}},artifacts:files.map(p=>({path:p,sha256:createHash('sha256').update(fs.readFileSync(path.join(root,p))).digest('hex')}))};
  const requested=[],state={corrupt:false,change:false};
  const original=globalThis.fetch;resetCatalogCache();
  globalThis.fetch=async input=>{
    const p=new URL(input).pathname.slice(1);requested.push(p);
    if (p==='data/manifest.json') return Response.json({...manifest,generationId:state.change && requested.some(p=>/ontologies-\d/.test(p))?'G2':'G1'});
    assert(!['data/ontologies.json','data/software.json'].includes(p),'Must not fetch full datasets');
    const body=fs.readFileSync(path.join(root,p));
    return new Response(state.corrupt && /ontologies-\d/.test(p)?Buffer.from('[]'):body);
  };
  t.after(()=>{globalThis.fetch=original;resetCatalogCache();});
  const request=async p=>{const response=await worker.fetch(new Request(`https://api.test${p}`),{ORIGIN:'https://origin.test',EMBEDDINGS_PAUSED:'true'});return {status:response.status,body:await response.json()};};
  return {items,requested,state,request};
}

test('health reads manifest counts without downloading any records',async t=>{
  const f=fixture(t),r=await f.request('/health');
  assert.equal(r.status,200);assert.equal(r.body.total_ontologies,180);
  assert.deepEqual(f.requested,['data/manifest.json','data/tag-vocabularies.json']);
});
test('compact search preserves matching, order, totals and complete result records',async t=>{
  const f=fixture(t);
  for (const q of ['knowledge graph','alias17','https://www.wikidata.org/wiki/Q8','related ontology','nonexistent']) {
    const r=await f.request(`/search?q=${encodeURIComponent(q)}&limit=3`);
    const expected=f.items.filter(i=>matchesTextQuery(i,q));
    assert.equal(r.status,200);assert.equal(r.body.total,expected.length);assert.deepEqual(r.body.results,expected.slice(0,3));
  }
  assert.equal(f.requested.filter(p=>p==='data/api-search/ontologies.json').length,1,'reuse verified index');
});
test('50-result search stays within Free subrequest limit',async t=>{
  const f=fixture(t),r=await f.request('/search?q=ontology&limit=50');
  assert.equal(r.status,200);assert.equal(r.body.results.length,50);assert(f.requested.length<45);
});
test('shared tags and categories preserve filtering without full datasets',async t=>{
  const f=fixture(t);
  for (const filter of ['tools=tool%3Ardf','category=Healthcare','domains=domain%3Ahealth']) {
    const r=await f.request(`/search?q=knowledge&limit=3&${filter}`);
    assert.equal(r.status,200);assert.deepEqual(r.body.results,f.items.filter(i=>matchesTextQuery(i,'knowledge')).slice(0,3));
  }
  const noMatch=await f.request('/search?q=knowledge&tools=tool%3Amissing');
  assert.equal(noMatch.body.total,0);
});
test('tampered result shard fails closed',async t=>{
  const f=fixture(t);f.state.corrupt=true;
  const r=await f.request('/search?q=ontology');
  assert.equal(r.status,503);assert.match(JSON.stringify(r.body),/digest mismatch/);
});
test('catalog changing during hydration fails closed',async t=>{
  const f=fixture(t);f.state.change=true;
  const r=await f.request('/search?q=ontology');
  assert.equal(r.status,503);assert.match(JSON.stringify(r.body),/Catalog changed/);
});

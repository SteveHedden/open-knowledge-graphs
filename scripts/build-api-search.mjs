// Build disposable search projections from the canonical catalog. Full records
// remain available in checksum-verified shards; no information is discarded.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {buildSemanticProjection, exactIdentifierValues} from '../api/src/semantic.js';

const hash = value => createHash('sha256').update(value).digest('hex');
export function buildApiSearch(root) {
  const sources = ['ontologies', 'software'].map(name => {
    const raw = fs.readFileSync(path.join(root, `data/${name}.json`));
    return {name, raw, items: JSON.parse(raw).items};
  });
  // At most 31 shard fetches even for a broad 50-result request, leaving room
  // for manifests, indexes and metadata within the Free subrequest allowance.
  const chunkSize = Math.max(1, Math.ceil(sources.reduce((n,s) => n+s.items.length,0)/30));
  const output = path.join(root, 'data/api-search');
  fs.mkdirSync(output, {recursive:true});
  const written = new Set();
  const write = (name, value) => {
    const bytes = JSON.stringify(value);
    fs.writeFileSync(path.join(output,name), bytes);
    written.add(name);
    return hash(bytes);
  };
  for (const {name,raw,items} of sources) {
    const shards=[], rows=[], filters=[];
    for (let start=0;start<items.length;start+=chunkSize) {
      const chunk=items.slice(start,start+chunkSize), shard=shards.length;
      const filename=`${name}-${shard}.json`;
      shards.push({path:`data/api-search/${filename}`,sha256:write(filename,chunk)});
      chunk.forEach((item,offset) => {
        filters.push({categories:item.categories || [item.category || ''],
          sharedTags:Object.fromEntries(['tools','activities','domains'].map(d => [d,(item.sharedTags?.[d] || []).map(t=>({id:t.id}))]))});
        rows.push({
        text:buildSemanticProjection(item).toLowerCase(), identifiers:exactIdentifierValues(item),
        wikidataId:item.wikidataId, canonicalUrl:item.canonicalUrl,
        shard, offset,
      });});
    }
    const filterPath=`data/api-search/${name}-filters.json`;
    write(`${name}-filters.json`,filters);
    write(`${name}.json`, {schemaVersion:1,sourceSha256:hash(raw),count:items.length,shards,filterPath,items:rows});
  }
  for (const name of fs.readdirSync(output)) {
    if (/^(ontologies|software)(-\d+)?\.json$/.test(name) && !written.has(name)) fs.unlinkSync(path.join(output,name));
  }
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) buildApiSearch(path.resolve(process.argv[2] || '.'));

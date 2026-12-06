import {normalizeText} from './semantic.js';

let cache = new Map();
export function resetSearchIndexCache() { cache = new Map(); }
export function hasSearchIndexes(manifest, datasets) {
  return datasets.every(name => manifest.artifacts?.some(a => a.path === `data/api-search/${name}.json`));
}
export async function loadSearchIndexes(env, manifest, datasets, verifiedJson, includeFilters=false) {
  const indexes=[];
  for (const name of datasets) {
    const path=`data/api-search/${name}.json`;
    const digest=manifest.artifacts.find(a=>a.path===path)?.sha256;
    let entry=cache.get(name);
    if (entry?.digest !== digest) {
      const value=await verifiedJson(env,manifest,path);
      entry={digest,value}; cache.set(name,entry);
    }
    const value=entry.value;
    const expected=manifest.artifacts.find(a=>a.path===`data/${name}.json`)?.sha256;
    const count=manifest.counts.records[name==='ontologies'?'resources':'software'];
    if (value.schemaVersion!==1 || value.sourceSha256!==expected || value.count!==count || value.items?.length!==count) throw new Error(`Invalid search index contract: ${name}`);
    if (includeFilters) {
      const filterDigest=manifest.artifacts.find(a=>a.path===value.filterPath)?.sha256;
      if (entry.filterDigest!==filterDigest || !entry.value.filters) {
        const filters=await verifiedJson(env,manifest,value.filterPath);
        if (filters.length!==value.count) throw new Error(`Invalid search filter count: ${name}`);
        entry.value.filters=filters;entry.filterDigest=filterDigest;
      }
    }
    indexes.push(entry.value);
  }
  return indexes;
}
export function queryMatcher(query) {
  const normalized=normalizeText(query).toLowerCase(), terms=normalized.split(/\s+/);
  return row => !normalized || row.identifiers.includes(normalized) || terms.every(term=>row.text.includes(term));
}
export async function hydrateMatches(env,manifest,matches,verifiedJson) {
  const groups=new Map(), results=new Array(matches.length);
  matches.forEach(({index,row},position)=>{
    const shard=index.shards[row.shard];
    if (!shard || !manifest.artifacts?.some(a=>a.path===shard.path && a.sha256===shard.sha256)) throw new Error('Invalid search result shard contract');
    if (!groups.has(shard.path)) groups.set(shard.path,[]);
    groups.get(shard.path).push({row,position});
  });
  // Sequential reads bound peak memory to the index, one shard and the results.
  for (const [path,group] of groups) {
    const records=await verifiedJson(env,manifest,path);
    for (const {row,position} of group) {
      const record=records[row.offset];
      if (!record || record.wikidataId!==row.wikidataId || record.canonicalUrl!==row.canonicalUrl) throw new Error('Search result identity mismatch');
      results[position]=record;
    }
  }
  return results;
}

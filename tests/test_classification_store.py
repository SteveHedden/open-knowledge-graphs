"""Storage migration must preserve review semantics and snapshot isolation."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from rdflib import Graph,Literal,URIRef
from rdflib.namespace import RDF
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import classification_review as review
import classification_store as store
import shared_tags as tags
import dataset_snapshots as snapshots
import test_classification_review as fixtures

class CompactStoreTests(unittest.TestCase):
 setUp=fixtures.ReviewTests.setUp
 result=fixtures.ReviewTests.result
 prepare=fixtures.ReviewTests.prepare
 def save(self,result):
  nodes={result['id']:{a['target']:result['id']+'/assignment' for a in result['assignments']}}
  # Fixture digest uses the production normalized contract.
  result['digest']=tags.digest({k:v for k,v in result.items() if k not in ('id','digest')})
  store.write_reviews(self.root,[result],nodes)
  return nodes
 def test_round_trip_preserves_digest_and_shared_context(self):
  first=self.result();nodes=self.save(first)
  second=copy.deepcopy(first);second['id']+='/second';self.save(second)
  self.assertEqual(review.load_results(self.root),sorted([first,second],key=lambda r:r['id']))
  self.assertEqual(len(list((self.root/store.CONTEXTS).rglob('*.json'))),1)
  before={p:p.read_bytes() for p in (self.root/store.DIRECTORY).rglob('*.json')}
  store.write_reviews(self.root,[first],nodes)
  self.assertEqual(before,{p:p.read_bytes() for p in before})
 def test_bad_hash_or_missing_context_fails_closed(self):
  result=self.result();self.save(result)
  p=next((self.root/store.CONTEXTS).rglob('*.json'))
  p.write_text('{}')
  with self.assertRaisesRegex(ValueError,'checksum'):review.load_results(self.root)
  p.unlink()
  with self.assertRaises(FileNotFoundError):review.load_results(self.root)
 def test_changed_decision_cannot_reuse_review_identity(self):
  result=self.result();nodes=self.save(result)
  changed=copy.deepcopy(result);changed['outcome']='reviewed-empty';changed['assignments']=[]
  with self.assertRaisesRegex(ValueError,'Immutable'):store.write_reviews(self.root,[changed],{changed['id']:{}})
  self.assertEqual(review.load_results(self.root),[result])
 def test_assignment_identity_cannot_be_reused_by_new_review(self):
  result=self.result();nodes=self.save(result)
  second=copy.deepcopy(result);second['id']+='/second'
  with self.assertRaisesRegex(ValueError,'assignment'):store.write_reviews(self.root,[second],{second['id']:nodes[result['id']]})
  self.assertEqual(review.load_results(self.root),[result])
 def test_compact_review_retains_stale_evidence_and_correction_rules(self):
  result=self.result();self.save(result);loaded=review.load_results(self.root)
  r,assignments=self.prepare(results=loaded)
  self.assertEqual(r['assessment_status'],'complete');self.assertEqual(len(assignments),1)
  changed=copy.deepcopy(self.r);changed['fields']['description']='No Python required.'
  r,assignments=self.prepare(changed,results=loaded)
  self.assertEqual(r['assessment_status'],'pending');self.assertEqual(assignments,[])
  with patch.object(review,'corrections_hash',return_value='changed'):
   r,assignments=self.prepare(results=loaded)
  self.assertEqual(r['assessment_status'],'pending');self.assertEqual(assignments,[])
 def test_compact_evidence_preserves_content_and_context(self):
  result=self.result();p=next((self.root/'data/classification-evidence').rglob('*.json'));original=store.read(p)
  store.compact_evidence(self.root,p,'jobs')
  self.assertNotIn('vocabularyContext',store.read(p))
  self.assertEqual(store.evidence(self.root,p,'jobs'),original)
  review.validate_result(result,self.r,self.terms,self.root)
 def test_accidental_legacy_log_reappearance_fails_closed(self):
  result=self.result();self.save(result)
  (self.root/review.RESULTS).write_text('# Old worker output')
  with self.assertRaisesRegex(ValueError,'Both compact'):review.load_results(self.root)
 def test_review_file_digest_and_path_tampering_rejected(self):
  result=self.result();self.save(result);p=store.review_path(self.root,result)
  value=store.read(p);value['review']['reviewer']='tampered';p.write_text(json.dumps(value))
  with self.assertRaisesRegex(ValueError,'checksum'):store.load(self.root)

class MigrationTests(unittest.TestCase):
 def test_legacy_archive_and_lossless_migration_are_idempotent(self):
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);root=base/'repo';root.mkdir();archive=base/'private'
   g=Graph();O=tags.OKG;s=URIRef(tags.BASE+'reviews/old');g.add((s,RDF.type,O.ClassificationReview))
   subject=tags.BASE+'resource/example/';fields={'description':'Example science resource'};ctx={str(O.Example):'a'*64}
   values={'reviewSchemaVersion':'1','tagSubject':URIRef(subject),'recordKind':'resource',
    'sourceContentHash':tags.digest(fields),'reviewOutcome':'reviewed-empty','reviewedBy':'reviewer',
    'classificationMethod':'manual','reviewedAt':'2026-11-29T00:00:00Z','reviewScope':json.dumps(list(tags.DIMS)),
    'vocabularyContext':json.dumps(ctx),'correctionsHash':tags.digest([])}
   for k,v in values.items():g.add((s,O[k],v if isinstance(v,URIRef) else Literal(v)))
   legacy=root/review.RESULTS;legacy.parent.mkdir();g.serialize(legacy,format='turtle');original=legacy.read_bytes()
   expected=review.load_results(root)
   sid=tags.digest([subject,tags.digest(fields),ctx]);path=root/'data/classification-evidence/resource'/(sid+'.json')
   store.write(path,{'kind':'resource','subject':subject,'fields':fields,'vocabularyContext':ctx})
   report=review.migrate(root,archive)
   self.assertFalse(legacy.exists());self.assertEqual(review.load_results(root),expected)
   self.assertEqual(gzip.decompress(next(archive.glob('*.gz')).read_bytes()),original)
   self.assertEqual(report['legacySha256'],hashlib.sha256(original).hexdigest())
   self.assertTrue(review.migrate(root,archive)['alreadyMigrated'])
   self.assertEqual(store.evidence(root,path)['vocabularyContext'],ctx)
 def test_archive_cannot_be_inside_public_repository(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   with self.assertRaisesRegex(ValueError,'outside'):review.migrate(root,root/'archive')

class SnapshotContextTests(unittest.TestCase):
 def test_new_snapshots_carry_contexts_and_old_snapshots_cannot_erase_them(self):
  from test_dataset_snapshots import fixture
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);root=base/'root';fixture(root)
   ctx={'example':'a'*64};sha=store.save_context(root,'jobs',ctx)
   sid='b'*64;p=root/'data/classification-evidence/jobs'/(sid+'.json')
   store.write(p,{'kind':'jobs','fields':{},'vocabularyContextHash':sha})
   destination=base/'bundle';snapshots.bundle(root,'jobs',destination,'code')
   snapshots.verify(destination,'jobs')
   self.assertTrue(store.context_path(destination,'jobs',sha).exists())
   # A v1 snapshot has inline context and no context directory.
   import shutil
   shutil.rmtree(destination/store.CONTEXTS)
   store.write(destination/p.relative_to(root),{'kind':'jobs','fields':{},'vocabularyContext':ctx})
   snapshots.copy_dataset(destination,root,'jobs')
   self.assertEqual(store.evidence(root,p)['vocabularyContext'],ctx)
   self.assertNotIn('vocabularyContext',store.read(p))
   self.assertTrue(store.context_path(root,'jobs',sha).exists())

if __name__=='__main__':unittest.main()

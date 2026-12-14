import json, unittest
from pathlib import Path
from phase50b_discovery import run, normalize, fetch, MAX_BYTES
F=Path('fixtures/phase50b/feed.json')
ENV=dict(PHASE50B_LIVE_ENABLED='true',PHASE50B_FEED_AUTHORIZED='true',PHASE50B_ZERO_COST_CONFIRMED='true',PHASE50B_FEED_URL='https://example.com/feed',PHASE50B_FEED_HOST='example.com')
class DiscoveryTests(unittest.TestCase):
 def test_offline(self):
  r=run('offline',F,{},lambda *a:self.fail('network')); self.assertEqual(r['candidate_count'],2); self.assertEqual(r['duplicate_rows'],1); self.assertEqual(r['network_attempts'],0)
 def test_gates(self):
  for k in ENV:
   e=ENV.copy(); del e[k]; self.assertEqual(run('live',F,e,lambda *a:self.fail('network'))['status'],'BLOCKED')
 def test_live_mock(self):
  calls=[]
  def transport(*a): calls.append(a); return F.read_bytes()
  r=run('live',F,ENV,transport); self.assertEqual(len(calls),1); self.assertEqual(r['status'],'LIVE_DISCOVERY_COLLECTED_UNVERIFIED'); self.assertEqual(r['verified_live_opportunities'],0)
 def test_excluded(self):
  r=run('offline',F,{}); self.assertEqual(r['products'][2]['status'],'EXCLUDED_INGESTIBLE'); self.assertEqual(r['products'][3]['status'],'PENDING_CLASSIFICATION')
 def test_conflict(self):
  d=json.loads(F.read_text()); d['products'][-1]['title']='Different'; r=normalize(json.dumps(d).encode(),'now'); self.assertEqual(r['products'][0]['status'],'PENDING_CONFLICT')
 def test_invalid(self):
  for raw in [b'{}',b'not json',b'x'*(MAX_BYTES+1)]:
   with self.assertRaises(ValueError): normalize(raw,'now')
 def test_failure_no_retry(self):
  calls=[]
  def fail(*a): calls.append(a); raise OSError('secret')
  r=run('live',F,ENV,fail); self.assertEqual(len(calls),1); self.assertNotIn('secret',str(r)); self.assertEqual(r['status'],'PROVIDER_ERROR')
 def test_endpoint(self):
  for url in ['http://example.com','https://other.com','https://user@example.com','https://example.com:8080']:
   with self.assertRaises(ValueError): fetch(url,'example.com')
 def test_wrong_market(self):
  d=json.loads(F.read_text()); d['marketplace']='Amazon US'
  with self.assertRaises(ValueError): normalize(json.dumps(d).encode(),'now')
 def test_safety(self):
  r=run('offline',F,{}); self.assertFalse(r['production_ready']); self.assertFalse(r['purchases_enabled']); self.assertEqual(r['database_writes'],0)

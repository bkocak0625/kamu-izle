import unittest
from unittest.mock import patch
import requests
import iskur_http as h
import iskur_queue as q
import scan

class Clock:
 def __init__(self):self.t=1000;self.sleeps=[]
 def now(self):return self.t
 def sleep(self,n):self.sleeps.append(n);self.t+=n

def item(name,src):
 return (name,name,'Ankara','','',src)
def failed(reason):
 return ([],False,0,{'error':reason})
OK=([],True,0,{})

class Queue(unittest.TestCase):
 def test_known_and_categories_interleaved(self):
  items=[item('w0','İŞKUR işçi'),item('w1','İŞKUR işçi'),item('w2','İŞKUR işçi'),item('m1','İŞKUR memur'),item('m2','İŞKUR memur')]
  self.assertEqual([i[1] for i in q.arrange(items,{'w0'})],['w0','m1','w1','m2','w2'])
 def test_only_transient_retry_and_count_once(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep);calls=[]
  def inspect(i):
   u=i[1];calls.append(u)
   if u=='gone':return failed('HTTP 410')
   if u=='work' and calls.count(u)==1:return failed('HTTP 503')
   return OK
  with patch('iskur_queue.time.monotonic',clock.now),patch('iskur_queue.time.sleep',clock.sleep):
   results,retried,recovered=q.run([item('work','İŞKUR işçi'),item('gone','İŞKUR memur')],set(),inspect,p)
  self.assertEqual(calls,['gone','work','work'])
  self.assertEqual(retried,{'work'});self.assertEqual(recovered,{'work'})
  self.assertEqual(len(results),2)
 def test_cooldown_and_recovery(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep)
  for expected in (5,10,20):
   p.failure(h.http_error(503,'https://www.iskur.gov.tr/'))
   self.assertEqual(p.remaining(),expected)
   if expected<=15:p.before()
  with self.assertRaises(h.Deferred):p.before()
  clock.sleep(p.remaining());p.before();p.success()
  self.assertEqual(p.failures,0)
  p.before();self.assertAlmostEqual(clock.sleeps[-1],1.5)
 def test_retry_after_and_explicit_rate_limit(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep)
  err=h.http_error(503,'https://www.iskur.gov.tr/');err.response.headers['Retry-After']='120'
  p.failure(err);self.assertEqual(p.remaining(),120)
  p.failure(h.http_error(429,'https://www.iskur.gov.tr/'));self.assertTrue(p.stopped)
  with self.assertRaises(h.Deferred):p.before()
 def test_explicit_denial_prevents_fallback(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep)
  with patch('iskur_http.PACING',p),patch('iskur_http._requests_once',side_effect=h.http_error(403,'https://www.iskur.gov.tr/')),patch('iskur_http._curl_once') as curl:
   with self.assertRaises(requests.exceptions.HTTPError):h.fetch('https://www.iskur.gov.tr/medya/a.pdf')
   curl.assert_not_called();self.assertTrue(p.stopped)
 def test_pacer_counts_partial_as_progress(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep)
  p.failure(h.http_error(503,'https://www.iskur.gov.tr/'))
  p.failure(h.Interrupted('partial',b'%PDF-abc','"tag"',50))
  self.assertEqual(p.failures,0);self.assertAlmostEqual(p.remaining(),1.5)
 def test_queue_stops_after_restriction(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep);calls=[]
  def inspect(i):
   calls.append(i[1]);p.stopped=True;return failed('HTTP 429')
  result,ret,rec=q.run([item('m','İŞKUR memur'),item('w','İŞKUR işçi')],set(),inspect,p)
  self.assertEqual(calls,['m']);self.assertFalse(ret);self.assertFalse(rec)
  self.assertFalse(result['w'][1])
 def test_queue_waits_for_deferred_source_once(self):
  clock=Clock();p=h.HostPacer(clock.now,clock.sleep);calls=[]
  def inspect(i):
   calls.append(i[1])
   if calls.count(i[1])==1:
    p.next_at=clock.now()+30;return failed('İŞKUR geçici bağlantı molası')
   return OK
  with patch('iskur_queue.time.monotonic',clock.now),patch('iskur_queue.time.sleep',clock.sleep):
   out,ret,rec=q.run([item('a','İŞKUR memur')],set(),inspect,p)
  self.assertEqual(clock.sleeps,[30]);self.assertEqual(ret,{'a'});self.assertEqual(rec,{'a'})
 def test_deferred_reason_not_false_read(self):
  self.assertEqual(scan.reason(h.Deferred('İŞKUR geçici bağlantı molası')),'İŞKUR geçici bağlantı molası')

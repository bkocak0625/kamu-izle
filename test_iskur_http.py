import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import requests
import iskur_http as h

URL='https://www.iskur.gov.tr/medya/example/scan.pdf'
TAG='"abc"'
BODY=b'%PDF-1.5\n'+b'x'*100+b'\n%%EOF\n'

class IskurHTTP(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.env=patch.dict('os.environ',{'KAMU_CACHE':self.tmp.name})
  self.env.start()
  self.addCleanup(self.env.stop);self.addCleanup(self.tmp.cleanup)
  self.sleep=patch('iskur_http.time.sleep');self.sleep.start();self.addCleanup(self.sleep.stop)
 def test_fresh_and_conditional(self):
  with patch('iskur_http.requests_once',side_effect=[(200,{'ETag':TAG},BODY),(304,{'ETag':TAG},b'')]) as get:
   self.assertEqual(h.fetch(URL),BODY)
   self.assertEqual(h.fetch(URL),BODY)
   self.assertEqual(get.call_args_list[1].args,(URL,{'If-None-Match':TAG}))
 def test_changed_document(self):
  h.remember(URL,BODY,TAG);new=BODY.replace(b'x',b'y')
  with patch('iskur_http.requests_once',return_value=(200,{'ETag':'"new"'},new)):
   self.assertEqual(h.fetch(URL),new)
  self.assertEqual(h.cached(URL),(new,'"new"'))
 def test_broken_stream_resumes(self):
  partial=h.Interrupted('broken pipe',BODY[:50],TAG,len(BODY))
  with patch('iskur_http.requests_once',side_effect=[partial,(206,{'ETag':TAG,'Content-Range':f'bytes 50-{len(BODY)-1}/{len(BODY)}'},BODY[50:])]) as get:
   self.assertEqual(h.fetch(URL),BODY)
   self.assertEqual(get.call_args_list[-1].args,(URL,{'Range':f'bytes=50-{len(BODY)-1}','If-Range':TAG}))
 def test_range_recovers_multiple_segments_and_interrupted_segment(self):
  part=h.Interrupted('start',BODY[:20],TAG,len(BODY));more=h.Interrupted('mid',BODY[20:30],TAG,len(BODY),20)
  def response(start,end):
   return 206,{'ETag':TAG,'Content-Range':f'bytes {start}-{end}/{len(BODY)}'},BODY[start:end+1]
  with patch('iskur_http.RANGE_SIZE',40),patch('iskur_http.requests_once',side_effect=[more,response(30,69),response(70,109),response(110,len(BODY)-1)]):
   self.assertEqual(h.resume(URL,part),BODY)
 def test_resume_rejected_if_tag_or_range_changes(self):
  part=h.Interrupted('broken pipe',BODY[:50],TAG,len(BODY))
  for headers in ({'ETag':'"new"','Content-Range':f'bytes 50-{len(BODY)-1}/{len(BODY)}'},{'ETag':TAG,'Content-Range':f'bytes 49-{len(BODY)-1}/{len(BODY)}'}):
   with self.assertRaises(ValueError):h.finish(URL,(206,headers,BODY[50:]),None,part)
  self.assertIsNone(h.cached(URL))
 def test_range_ignored_full_new_document(self):
  part=h.Interrupted('broken pipe',BODY[:50],TAG,len(BODY));new=BODY.replace(b'x',b'z')
  self.assertEqual(h.finish(URL,(200,{'ETag':'"new"'},new),None,part),new)
 def test_transport_recovery(self):
  for e in (requests.exceptions.ConnectionError('broken pipe'),requests.exceptions.Timeout('timeout'),requests.exceptions.ChunkedEncodingError('chunked')):
   with patch('iskur_http.requests_once',side_effect=e) as first,patch('iskur_http.curl_once',return_value=(200,{'ETag':TAG},BODY)) as second:
    self.assertEqual(h.fetch(URL),BODY)
    self.assertEqual(first.call_count,1);self.assertEqual(second.call_count,1)
 def test_fallback_range_probe(self):
  with patch('iskur_http.RANGE_SIZE',50),patch('iskur_http.requests_once',side_effect=[requests.exceptions.Timeout('timeout'),(206,{'ETag':TAG,'Content-Range':f'bytes 50-99/{len(BODY)}'},BODY[50:100]),(206,{'ETag':TAG,'Content-Range':f'bytes 100-{len(BODY)-1}/{len(BODY)}'},BODY[100:])]),patch('iskur_http.curl_once',return_value=(206,{'ETag':TAG,'Content-Range':f'bytes 0-49/{len(BODY)}'},BODY[:50])) as curl:
   self.assertEqual(h.fetch(URL),BODY)
   curl.assert_called_once_with(URL,{'Range':'bytes=0-49'})
 def test_partial_survives_failure_and_is_revalidated(self):
  part=h.Interrupted('start',BODY[:20],TAG,len(BODY))
  with patch('iskur_http.requests_once',side_effect=[h.http_error(503,URL),h.http_error(503,URL)]):
   with self.assertRaises(requests.exceptions.HTTPError):h.resume(URL,part)
  self.assertIsNone(h.cached(URL))
  self.assertEqual(h.load_partial(URL).partial,BODY[:20])
  with patch('iskur_http.requests_once',return_value=(206,{'ETag':TAG,'Content-Range':f'bytes 20-{len(BODY)-1}/{len(BODY)}'},BODY[20:])) as get:
   self.assertEqual(h.fetch(URL),BODY)
   get.assert_called_once_with(URL,{'Range':f'bytes=20-{len(BODY)-1}','If-Range':TAG})
  self.assertIsNone(h.load_partial(URL))
 def test_no_offline_freshness(self):
  h.remember(URL,BODY,TAG)
  with patch('iskur_http.requests_once',side_effect=requests.exceptions.Timeout),patch('iskur_http.curl_once',side_effect=requests.exceptions.Timeout):
   with self.assertRaises(requests.exceptions.Timeout):h.fetch(URL)
 def test_no_retry_for_denials_or_rate_limit(self):
  for status in (403,404,410,429):
   with patch('iskur_http.requests_once',side_effect=h.http_error(status,URL)),patch('iskur_http.curl_once') as second:
    with self.assertRaises(requests.exceptions.HTTPError):h.fetch(URL)
    second.assert_not_called()
 def test_corrupt_cache_or_invalid_partial(self):
  h.remember(URL,BODY,TAG);h.cache_paths(URL)[0].write_bytes(BODY[:-8])
  self.assertIsNone(h.cached(URL))
  with self.assertRaises(ValueError):h.finish(URL,(304,{},b''),None)
  with self.assertRaises(h.Interrupted):h.finish(URL,(200,{},BODY[:-8]),None)
 def test_list_not_cached_and_official_only(self):
  u='https://www.iskur.gov.tr/ilanlar/'
  with patch('iskur_http.requests_once',return_value=(200,{'ETag':TAG},b'<html>test</html>')):
   self.assertEqual(h.fetch(u),b'<html>test</html>')
   self.assertIsNone(h.cached(u))
  with self.assertRaises(ValueError):h.fetch('https://iskur.gov.tr.example.org/scan.pdf')
 def test_gate_does_not_affect_other_sources(self):
  import scan
  with patch('iskur_http.fetch',return_value=BODY) as get,patch('scan.raw_get',return_value=b'other') as other:
   self.assertEqual(scan.get(URL),BODY)
   self.assertEqual(scan.get('https://example.gov.tr/notice'),b'other')
   get.assert_called_once_with(URL);other.assert_called_once()

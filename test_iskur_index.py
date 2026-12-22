import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlparse
import requests
import scan
import iskur_index as i
import iskur_http as h

BASE='https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/'
DAY='2026-12-22'
def page(city,links=(),expected=None):
 count=len(links) if expected is None else expected
 rows=''.join(f'<tr data-file-url="{x}"><td>25.12.2026 00:00</td><td>Personel alımı</td></tr>' for x in links)
 return (f'<html><div data-iladi="{city}" data-count="{count}"></div><div><h3>{city} iline ait İlanlar</h3>'+('<table>'+rows+'</table>' if links else city+' iline ait ilan bulunamadı.')+'</div></html>').encode()

class Index(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.env=patch.dict('os.environ',{'KAMU_CACHE':self.tmp.name})
  self.env.start();self.addCleanup(self.env.stop);self.addCleanup(self.tmp.cleanup)
 def collect(self,get,day=DAY):
  return i.collect(BASE,get,scan.norm,scan.date,day,scan.reason)
 def test_direct_no_main_map(self):
  calls=[]
  def get(u):
   calls.append(u);city=parse_qs(urlparse(u).query)['il'][0]
   return page(city,['/medya/'+i.ROUTES[city]+'.pdf'] if city!='Antalya' else [])
  rows,fresh,stale,states,errors=self.collect(get)
  self.assertEqual(len(calls),3);self.assertEqual(len(rows),2);self.assertEqual(len(fresh),2)
  self.assertFalse(stale);self.assertFalse(errors);self.assertEqual(states['Antalya']['state'],'ok')
  self.assertEqual(rows[0][4],'2026-12-24')
 def test_failed_city_preserves_catalog_not_fresh(self):
  i.save_catalog(BASE,'Ankara','2026-12-21',[('Personel alımı','https://www.iskur.gov.tr/medya/old.pdf','Ankara','','2026-12-24')])
  def get(u):
   city=parse_qs(urlparse(u).query)['il'][0]
   if city=='Ankara':raise requests.exceptions.Timeout()
   return page(city)
  rows,fresh,stale,states,errors=self.collect(get)
  self.assertEqual(len(rows),1);self.assertFalse(fresh);self.assertEqual(stale,{rows[0][1]})
  self.assertEqual(states['Ankara']['state'],'unavailable');self.assertTrue(errors)
 def test_verified_empty_replaces_previous(self):
  i.save_catalog(BASE,'Ankara','2026-12-21',[('Personel alımı','https://www.iskur.gov.tr/medya/old.pdf','Ankara','','2026-12-24')])
  rows,*_=self.collect(lambda u:page(parse_qs(urlparse(u).query)['il'][0]))
  self.assertFalse(rows)
  self.assertFalse(i.load_catalog(BASE,'Ankara','2026-12-23'))
 def test_count_mismatch_keeps_observed_and_old(self):
  i.save_catalog(BASE,'Ankara','2026-12-21',[('Personel alımı','https://www.iskur.gov.tr/medya/old.pdf','Ankara','','2026-12-24')])
  def get(u):
   city=parse_qs(urlparse(u).query)['il'][0]
   return page(city,['/medya/new.pdf'],expected=2) if city=='Ankara' else page(city)
  rows,fresh,stale,states,errors=self.collect(get)
  self.assertEqual(len(rows),2);self.assertEqual(len(fresh),1);self.assertEqual(len(stale),1)
  self.assertEqual(states['Ankara']['state'],'partial')
 def test_wrong_city_is_not_valid_and_empty_requires_evidence(self):
  with self.assertRaises(ValueError):i.parse_city(page('Antalya'),BASE,'Ankara',scan.norm,scan.date)
  with self.assertRaises(ValueError):i.parse_city(b'<html><div><h3>Ankara iline ait ilanlar</h3></div></html>',BASE,'Ankara',scan.norm,scan.date)
 def test_old_expired_links_not_recovered(self):
  i.save_catalog(BASE,'Ankara','2026-12-20',[('old','https://www.iskur.gov.tr/a.pdf','Ankara','','2026-12-21')])
  self.assertFalse(i.load_catalog(BASE,'Ankara',DAY))
 def test_compressed_index_separate_from_pdf(self):
  raw=page('Ankara')
  with patch('iskur_http.requests_once',return_value=(200,{},raw)) as req,patch('iskur_http.curl_once') as curl:
   self.assertEqual(h.fetch_index(BASE),raw)
   self.assertEqual(req.call_args.args[1]['Accept-Encoding'],'gzip, deflate')
   curl.assert_not_called()
 def test_incomplete_html_retried(self):
  raw=page('Ankara')
  with patch('iskur_http.requests_once',return_value=(200,{},b'<html>partial')),patch('iskur_http.curl_once',return_value=(200,{},raw)) as curl,patch('iskur_http.time.sleep'):
   self.assertEqual(h.fetch_index(BASE),raw)
   self.assertEqual(curl.call_args.args[1]['Accept-Encoding'],'gzip, deflate')
 def test_withdrawal_only_for_fully_confirmed_city(self):
  prev=[dict(source='İŞKUR işçi',city='Ankara',url='a'),dict(source='İŞKUR işçi',city='Antalya',url='b'),dict(source='İŞKUR işçi',city='Eskişehir',url='c')]
  status={'İŞKUR işçi':{'cityIndex':{'Ankara':{'state':'ok'},'Antalya':{'state':'unavailable'},'Eskişehir':{'state':'ok'}}}}
  self.assertEqual(scan.iskur_previous_state(prev,status,{'c'}),({'a'},{'b'}))

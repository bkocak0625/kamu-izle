import json,tempfile
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import requests
import scan

AT=datetime.fromisoformat('2026-12-22T12:00:00+03:00')
URL='https://www.iskur.gov.tr/medya/2gooxyak/scan.pdf'
ROW=dict(id='676de1fe13e267ac5b',url=URL,source='İŞKUR işçi',title='Tepebaşı SYDV Eğitmen Alımı · Eğitmen',role='Eğitmen',city='Eskişehir',sourceCity='Eskişehir',kind='PDR',verifiedDates=True,start='2026-12-21',end='2026-12-24',clock='17:00',opening='',seen='2026-12-21')

class Memory(TestCase):
 def test_retain_and_expire(self):
  rows={}
  scan.keep_unreadable([ROW],rows,{URL:'Bağlantı kesildi'},set(),AT)
  self.assertEqual(rows[ROW['id']]['lastVerified'],'2026-12-21')
  self.assertEqual(rows[ROW['id']]['recheckReason'],'Bağlantı kesildi')
  again={}
  scan.keep_unreadable(list(rows.values()),again,{URL:'Zaman aşımı'},set(),datetime.fromisoformat('2026-12-23T12:00:00+03:00'))
  self.assertEqual(again[ROW['id']]['lastVerified'],'2026-12-21')
  expired={}
  scan.keep_unreadable(list(again.values()),expired,{URL:'Zaman aşımı'},set(),datetime.fromisoformat('2026-12-24T17:00:00+03:00'))
  self.assertEqual(expired,{})
 def test_no_resurrection_after_correction_or_readable_rejection(self):
  for failures,excluded in (({URL:'timeout'},{URL}),({},set()),({URL:'HTTP 410'},set())):
   rows={}
   scan.keep_unreadable([ROW],rows,failures,excluded,AT)
   self.assertFalse(rows)
 def test_fresh_row_wins(self):
  fresh=dict(ROW,seen='2026-12-22')
  rows={ROW['id']:fresh}
  scan.keep_unreadable([ROW],rows,{URL:'timeout'},set(),AT)
  self.assertEqual(rows[ROW['id']],fresh)
  self.assertNotIn('recheckReason',fresh)
 def test_previous_snapshot_and_direct_recheck(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'data.js'
   p.write_text('window.DATA='+json.dumps(dict(version=9,rows=[ROW,dict(ROW,city='İzmir'),dict(ROW,end='2026-12-21')],timed={'rows':[]})))
   previous=scan.previous_rows(p,AT)
  self.assertEqual(previous,[ROW])
  items={};sources={'İŞKUR işçi':'https://www.iskur.gov.tr/'}
  scan.add_previous_items(items,previous,sources,{})
  self.assertEqual(items[scan.identity(URL)][1],URL)
  revised=('Tepebaşı Eğitmen Alımı',URL,'Eskişehir','2026-12-21','2026-12-22')
  items={}
  scan.add_previous_items(items,previous,sources,{'İŞKUR işçi':[revised]})
  self.assertEqual(items[scan.identity(URL)],(*revised,'İŞKUR işçi'))

 def test_last_day_without_clock_retained_as_pending(self):
  at=datetime.fromisoformat('2026-12-24T12:00:00+03:00')
  row=dict(ROW,clock='',excerpt='PDR lisans mezunu olmak')
  self.assertEqual(scan.active_window(row['start'],row['end'],'',False,at),'unknown')
  self.assertTrue(scan.last_day_unknown(row['start'],row['end'],'',False,at))
  self.assertFalse(scan.last_day_unknown(row['start'],row['end'],'',True,at))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'data.js'
   with patch('scan.datetime') as dt:
    dt.now.return_value=at
    scan.publish({}, {}, {}, {}, {}, {}, set(), {row['id']: row}, {row['source']:'https://www.iskur.gov.tr/'},0,1,1,p)
   data=json.loads(p.read_text()[12:])
   self.assertEqual(data['rows'],[])
   self.assertEqual(data['pending'][0]['id'],row['id'])
   self.assertIn('kapanış saati',data['pending'][0]['recheckReason'])
   self.assertEqual(len(scan.previous_rows(p,at)),1)
   self.assertEqual(scan.previous_rows(p,datetime.fromisoformat('2026-12-25T00:00:00+03:00')),[])

 def test_last_day_recheck_does_not_resurrect_cancelled_or_removed_file(self):
  at=datetime.fromisoformat('2026-12-24T12:00:00+03:00')
  row=dict(ROW,clock='')
  for failure,excluded,expected in [('Zaman aşımı',set(),True),('HTTP 404',set(),False),('HTTP 410',set(),False),('Zaman aşımı',{URL},False)]:
   rows={};scan.keep_unreadable([row],rows,{URL:failure},excluded,at)
   self.assertEqual(bool(rows),expected)


class CriticalCatalog(TestCase):
 def test_rss_cache_is_discovery_only_and_expires(self):
  url=scan.KARIYER_RSS
  row=('Örnek kurum personel alımı','https://kariyerkapisi.gov.tr/IlanDetay?i=abcd','','','')
  old={};st={'error':''}
  self.assertEqual(scan.catalog_links('Kariyer Kapısı',url,st,[row],{},old,AT),[row])
  for error,at,expected in [('Bağlantı kurulamadı',AT,[row]),('HTTP 403',AT,[]),('HTTP 410',AT,[]),('Zaman aşımı',datetime.fromisoformat('2026-12-30T12:00:00+03:00'),[])]:
   st={'error':error};new={}
   self.assertEqual(scan.catalog_links('Kariyer Kapısı',url,st,[],old,new,at),expected)
   self.assertEqual(st['liveCount'],0)
   self.assertEqual(st['cachedCount'],len(expected))
   if new:self.assertEqual(new[url]['day'],'2026-12-22')

 def test_gazette_cache_is_bound_to_exact_index(self):
  url='https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/12/20261222-4.htm'
  pdf=url[:-4]+'-1.pdf'
  valid=('Kurum',pdf,'','','')
  wrong=('Kurum',pdf.replace('20261222','20261221'),'','','')
  st={'error':'Zaman aşımı'}
  old={url:dict(day='2026-12-22',links=[valid,wrong])}
  result=scan.catalog_links('Resmî Gazete 22.12',url,st,[],old,{},AT)
  self.assertEqual(result,[valid])
  self.assertEqual(st['cachedCount'],1)
  self.assertEqual(scan.catalog_links('Resmî Gazete 22.12',url,{'error':''},[],old,{},AT),[])

 def test_critical_coverage_and_priority(self):
  url='https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/12/20261222-4.htm'
  other=[(str(i),{'url':'https://x.gov.tr/','error':'Zaman aşımı'},[]) for i in range(10)]
  rg=('Resmî Gazete 22.12',{'url':url,'error':'Bağlantı kurulamadı'},[])
  self.assertEqual(scan.retry_index_order(other+[rg])[0],10)
  self.assertEqual(len(scan.retry_index_order(other+[rg])),8)
  coverage=scan.critical_coverage({'Kariyer Kapısı':{'indexError':'','error':'Bazı kurum kayıtları doğrulanamadı'},rg[0]:rg[1]})
  self.assertTrue(coverage['rssLive'])
  self.assertTrue(coverage['criticalIncomplete'])
  self.assertEqual(coverage['gazetteAvailable'],0)

 def test_curated_institutions_remain_when_rss_unavailable(self):
  registry={'institutions':{'Kurum':'https://x.gov.tr/','Harici':'https://example.com/'}}
  self.assertEqual(scan.register_rss_sources({},[],[],registry,fallback=True),{'Kurum':'https://x.gov.tr/'})

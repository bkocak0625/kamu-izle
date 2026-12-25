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


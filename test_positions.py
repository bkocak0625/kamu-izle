import unittest,json
from positions import classify_position,candidates
from documents import html_tables
from lxml import html
from rules import classify
class PositionTests(unittest.TestCase):
 def test_historical_rows(self):
  from pathlib import Path
  rows=json.loads(Path('benchmarks.json').read_text())
  self.assertGreaterEqual(len(rows),50)
  for r in rows:
   with self.subTest(source=r['source'],code=r['code']):
    self.assertEqual(bool(classify_position(r['role'],r['criteria'],exam_year=None)),r['expected'])
 def test_table_isolation(self):
  rows=[['Unvan','İlan Kodu','Adet','Aranan Nitelikler','KPSS Puan Türü','KPSS Taban Puanı'],['Büro Personeli','B01','5','Herhangi bir lisans programından mezun olmak','P3','En az 72,12345'],['Büro Personeli','B02','2','İktisat lisans mezunu olmak','P3','80'],['Psikolog','P01','1','Psikoloji lisans mezunu olmak','P3','70'],['Psikolojik Danışman','P02','3','PDR lisans mezunu olmak','P3','73']]
  found=candidates('Kurum 4/B personel alım ilanı','2026 KPSS sınavı', [rows])
  self.assertEqual([x[1] for x in found],['B01','P02'])
  self.assertEqual(found[0][0]['limits'],{'3':72.12345})
  self.assertEqual(found[1][2],'3')
 def test_wrong_year(self):
  self.assertIsNone(classify_position('Büro Personeli','Herhangi bir lisans mezunu olmak; 2024 KPSSP3 (60 Puan)'))
 def test_unknown_year(self):
  r=classify_position('Büro Personeli','Herhangi bir lisans mezunu olmak; KPSSP3 (60 Puan)')
  self.assertEqual(r['limits'],{})
  self.assertIn('KPSS yılı / alternatif puan şartı doğrulanmalı',r['checks'])
 def test_explicit_no_score(self):
  r=classify_position('Memur','Herhangi bir lisans mezunu olmak; KPSS puanı aranmayacaktır.')
  self.assertEqual(r['score'],'KPSS aranmıyor')
 def test_restricted_faculty(self):
  self.assertIsNone(classify_position('Büro Personeli','İİBF fakültelerinin herhangi bir lisans programından mezun olmak'))
 def test_signature_no_role(self):
  self.assertEqual(candidates('Uzman alım ilanı','Finans uzmanı; herhangi bir lisans mezunu. Genel Sekreter',[]),[])
 def test_academic(self):
  self.assertEqual(candidates('Üniversite öğretim üyesi alım ilanı','PDR lisans mezunu olmak',[]),[])
 def test_html_table(self):
  a=html.fromstring('<table><tr><th>Unvan</th><th>Aranan Nitelikler</th></tr><tr><td>Memur</td><td>Herhangi bir lisans mezunu olmak</td></tr></table>')
  self.assertEqual(html_tables(a)[0][1][0],'Memur')
 def test_missing_credential(self):
  r=classify_position('Memur','Herhangi bir lisans programından mezun olmak; YDS en az 75')
  self.assertEqual(r['required'],['languageScore'])
 def test_alternative_credential(self):
  r=classify_position('Memur','Herhangi bir lisans programından mezun olmak; bilgisayar işletmeni sertifikasına sahip olmak veya bilgisayar dersi almak')
  self.assertFalse(r['required'])

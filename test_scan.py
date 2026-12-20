import unittest,scan
class Filters(unittest.TestCase):
 def test_exclude(self):
  for s in ['SYDV','İnfaz ve koruma','Zabıta','İtfaiye','KPSS-2026/2','Merkezi yerleştirme']:
   self.assertIsNone(scan.classify(s,'Memur'))
 def test_pdr(self):
  r=scan.classify('Eğitmen','Psikolojik Danışmanlık ve Rehberlik 2026 KPSS P3 en az 70')
  self.assertEqual(r['kind'],'PDR')
  self.assertEqual(r['limits'],{'3':70})
 def test_office(self):
  self.assertEqual(scan.classify('Büro personeli','Herhangi bir lisans mezunu KPSS şartı aranmaz')['kind'],'İdari')
 def test_driver(self):
  self.assertIsNone(scan.classify('Memur','B sınıfı sürücü belgesine sahip olmak'))
 def test_psychology(self):
  self.assertIsNone(scan.classify('Psikolog','Psikoloji lisans mezunu olmak'))
 def test_dates(self):
  self.assertEqual(scan.date('21.12.2026 17:00'),'2026-12-21')

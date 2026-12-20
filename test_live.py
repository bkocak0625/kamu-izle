from unittest import TestCase
from unittest.mock import patch
from datetime import datetime
from positions import candidates, classify_position
from periods import period
import scan

class Live(TestCase):
 def test_dated_brackets(self):
  self.assertEqual(period("Başvuru Tarihleri: [15/12/2026] – [29/12/2026] Başvurular, başlangıç tarihinde saat 09:00 itibarıyla başlayıp bitiş tarihinde saat 13:00 'te sona erecektir."),('2026-12-15','2026-12-29','13:00',False,'09:00'))
 def test_range(self):
  self.assertEqual(period("Başvurular 08/12/2026 tarihinde saat 09.00’da başlayacak olup, 22/12/2026 tarihinde saat 13:00’te sona erecektir."),('2026-12-08','2026-12-22','13:00',False,'09:00'))
 def test_last_day(self):
  self.assertEqual(period("Adaylar başvurularını 14.12.2026-20.12.2026 tarihleri arasında son gün saat 23:59’a kadar"),('2026-12-14','2026-12-20','23:59',False,''))
 def test_split(self):
  self.assertEqual(period("Başvuru Tarihleri: Başlangıç Tarihi: 08.12.2026 Bitiş Tarihi : 22.12.2026")[:2],('2026-12-08','2026-12-22'))
 def test_exam(self):
  self.assertFalse(period("Duyuru tarihi 12.12.2026 başvuru belgeleri sözlü sınav 14.12.2026-21.12.2026")[0])
 def test_conflict(self):
  self.assertTrue(period("Başvurular 11.12.2026 - 21.12.2026 Son Başvuru Tarihi: 20.12.2026")[3])
 def test_clock(self):
  for h,result in [('08:59','upcoming'),('09:00','active'),('12:59','active'),('13:00','expired')]:
   self.assertEqual(scan.active_window('2026-12-20','2026-12-20','13:00',False,datetime.fromisoformat('2026-12-20T'+h),'09:00'),result)
 def test_forms(self):
  s='Meslek Adı: Şoför Açık İş Sayısı: 9\nHerhangi bir lisans mezunu olmak\nMeslek Adı:Büro Personeli      Açık İş Sayısı: 2\nAranan Nitelikler\nİşletme mezunu olmak'
  self.assertEqual(candidates('İşçi alımı',s,[]),[])
  r=candidates('İşçi alımı',s.replace('İşletme','Herhangi bir lisans'),[])
  self.assertEqual(r[0][2],'2')
 def test_academic(self):
  self.assertFalse(classify_position('Psikolog','Psikoloji lisans programından mezun olmak. Klinik psikoloji yüksek lisansı.'))
  self.assertFalse(classify_position('Büro Personeli','Maliye ve işletme bölümlerinden birinden mezun olmak. KPSS P3 60'))
  self.assertFalse(classify_position('Büro Personeli','Herhangi bir lisans mezunu olmak. KPSS P93 60'))
 def test_role_header(self):
  self.assertEqual(len(candidates('Personel alımı','2026 KPSS',[[['Unvan','Pozisyon Kodu','Öğrenim Durumu'],['Memur','A11','Herhangi bir lisans mezunu olmak']]])),1)
 def test_unrelated_numbers(self):
  self.assertFalse(scan.detail_match('Kurum - 18 mühendis alımı',dict(title='Mühendis alımı',dates=True,headline='12 muhendis alimi'),'Kurum'))
 def test_confirmed(self):
  t='Üniversite sözleşmeli personel alım ilanı'
  data='Başvurular 15.12.2026-25.12.2026 saat 13.00'
  table=[['Unvan','Aranan Nitelikler','Görev Yeri','Adet'],['Büro Personeli','Herhangi bir lisans mezunu olmak. 2026 KPSS P3 en az 70','Antalya / Kepez','4'],['Psikolojik Danışman','PDR lisans mezunu olmak. KPSS şartı aranmaz','Ankara','1']]
  for extra,count in [('',2),(' İlan iptal edilmiştir.',0),(' ÖSYM tarafından yerleştirme yapılacaktır.',0)]:
   with patch('scan.read',return_value=(data+extra,0,[table])),patch('scan.today','2026-12-20'):
    rows=scan.inspect((t,'https://example.edu.tr/ilan','İzmir','','','Üniversite'))[0]
    self.assertEqual(len(rows),count)
    if count:self.assertEqual((rows[0]['city'],rows[0]['district'],rows[0]['limits']),('Antalya','Kepez',{'3':70.0}))

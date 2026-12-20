import unittest
from unittest.mock import patch
import scan
from rules import dates,publication,classify,candidate_title

class Filters(unittest.TestCase):
 def test_exclude(self):
  for s in ['SYDV','İnfaz ve koruma','Zabıta','İtfaiye','KPSS-2026/2','Merkezi yerleştirme']:
   self.assertIsNone(scan.classify(s,'Memur'))
 def test_pdr(self):
  r=classify('Eğitmen','Psikolojik Danışmanlık ve Rehberlik 2026 KPSS P3 en az 70')
  self.assertEqual(r['kind'],'PDR')
  self.assertEqual(r['limits'],{'3':70})
 def test_office(self):
  r=classify('Büro personeli','Herhangi bir lisans mezunu KPSS şartı aranmaz')
  self.assertEqual(r['kind'],'İdari');self.assertEqual(r['score'],'KPSS aranmıyor')
 def test_driver(self):
  self.assertIsNone(classify('Memur','B sınıfı sürücü belgesine sahip olmak'))
 def test_psychology(self):
  self.assertIsNone(classify('Psikolog','Psikoloji lisans mezunu olmak'))
 def test_dates(self):
  self.assertEqual(scan.date('21.12.2026 17:00'),'2026-12-21')
 def test_announcement_not_job(self):
  for t in ['02 Haziran 2026 Yerleşen Adaylardan İstenilen Belgeler','680 personel alımı tavan ve taban puanları','2019 Aday Memur Hizmet İçi Eğitimi','İdari Personel Şube Müdürlüğü','Personel Memnuniyet Anketleri']:
   self.assertIsNone(classify(t,'Büro personeli herhangi bir lisans mezunu'))
 def test_engineer(self):
  self.assertIsNone(classify('Adalet Bakanlığı Sözleşmeli Mühendis Alım İlanı','Adalet Bakanlığı memur sınav atama şartları ve mühendislik lisans programından mezun olmak'))
 def test_mixed(self):
  r=classify('Sözleşmeli Personel Alım İlanı','PDR lisans mezunu olmak KPSS P3 en az 70. Büro personeli herhangi bir lisans mezunu 2026 KPSS P3 en az 80')
  self.assertEqual(set(r['kinds']),{'PDR','İdari'});self.assertEqual(r['limits'],{})
 def test_unknown_kpss(self):
  r=classify('Büro Personeli','Herhangi bir lisans mezunu olmak; başvuru şartları')
  self.assertEqual(r['score'],'KPSS şartı belirsiz')
 def test_explicit_old_score(self):
  self.assertIsNone(classify('Büro Personeli','Herhangi bir lisans mezunu 2024 KPSS P3 en az 70'))
 def test_date_range(self):
  self.assertEqual(dates('Başvuru tarihleri: 25.12.2026-11.01.2027 adaylar ilana'),('2026-12-25','2027-01-11','',False))
 def test_single_day_clock(self):
  self.assertEqual(dates('Başvuru tarihleri 25.12.2026 / 09:00-16:00 saatleri arası'),('2026-12-25','2026-12-25','16:00',False))
 def test_turkish_month(self):
  self.assertEqual(dates('Başvurular 27 Aralık 2026 – 2 Ocak 2027 saat 17:30'),('2026-12-27','2027-01-02','17:30',False))
 def test_dates_not_exam(self):
  self.assertEqual(dates('İlan tarihi 01.12.2026 sınav tarihi 20.01.2027'),('','','',False))
 def test_short_range(self):
  self.assertEqual(dates('Başvuru tarihleri: 25-29 Aralık 2026'),('2026-12-25','2026-12-29','',False))
 def test_publication(self):
  self.assertEqual(publication('07 Mayıs 2026 Aile Bakanlığı ilanı'),'2026-05-07')
 def test_expired(self):
  with patch('scan.today','2026-12-20'),patch('scan.read',return_value=('Başvuru tarihleri 01.12.2026-10.12.2026',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])):
   r=scan.inspect(('Büro personeli alım ilanı','https://test.gov.tr/ilan','Ankara','','','İŞKUR memur'))
   self.assertEqual(r[0],[])
 def test_city_and_time(self):
  with patch('scan.today','2026-12-20'),patch('scan.read',return_value=('Başvuru tarihleri 25.12.2026 / 09:00-16:00',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])):
   r=scan.inspect(('Kurum personel alım ilanı · 25.12.2026 17:00','https://test.gov.tr/ilan','Ankara','','2026-12-25','İŞKUR işçi'))[0][0]
   self.assertEqual(r['city'],'');self.assertEqual(r['sourceCity'],'Ankara');self.assertEqual(r['clock'],'16:00');self.assertTrue(r['verifiedDates'])
 def test_list_date_not_verified(self):
  with patch('scan.today','2026-12-20'),patch('scan.read',return_value=('Personel alım ilanı',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])):
   r=scan.inspect(('Büro personeli alım ilanı','https://test.gov.tr/ilan','Ankara','','2026-12-25','İŞKUR memur'))[0][0]
   self.assertFalse(r['verifiedDates'])

class KariyerRssTests(unittest.TestCase):
 def test_feed_central_and_duplicate(self):
  good='<item><title>Üniversite 4/B alım</title><link>https://kariyerkapisi.gov.tr/IlanDetay?i=abc</link><category>Sözleşmeli Personel İlanları</category><pubDate>Sun, 20 Dec 2026 13:30:00 +0300</pubDate></item>'
  central='<item><title>Memur Alım İlanı</title><link>https://kariyerkapisi.gov.tr/IlanDetay?i=def</link><category>Merkezi Yerleştirme (ÖSYM)</category></item>'
  titlecentral='<item><title>KPSS-2026/2 tercih kılavuzu</title><link>https://kariyerkapisi.gov.tr/IlanDetay?i=ghi</link><category>B Grubu Memur</category></item>'
  invalid='<item><title>Memur</title><link>https://example.com/IlanDetay?i=123</link></item>'
  errors=[]
  rows=list(scan.kariyer_rss(('<rss><channel>'+good+good+central+titlecentral+invalid+'</channel></rss>').encode(),errors))
  self.assertEqual(rows,[('Üniversite 4/B alım','https://kariyerkapisi.gov.tr/IlanDetay?i=abc','','','')])
  self.assertEqual(len(errors),1)
 def test_empty_feed(self):
  with self.assertRaises(ValueError):list(scan.kariyer_rss(b'<rss><channel/></rss>',[]))
 def test_rss_only(self):
  with patch('scan.get',return_value=b'<rss><channel><item><title>Job</title><link>https://kariyerkapisi.gov.tr/IlanDetay?i=abc</link></item></channel></rss>') as get:
   name,status,found=scan.discover(('Kariyer Kapısı','https://kariyerkapisi.gov.tr/isealim'))
   get.assert_called_once_with(scan.KARIYER_RSS)
   self.assertEqual(status['count'],1)
   self.assertEqual(status['url'],scan.KARIYER_RSS)

 def test_blank_detail_not_readable(self):
  from lxml import html
  empty=html.fromstring('<html><head><title>Kariyer Kapısı</title></head><body><div id="div_AltIlan"></div>İlan Numarası Başvuru Başlangıç Başvuru Bitiş</body></html>')
  with patch('scan.get',return_value=b'<html/>'),patch('scan.render',return_value=empty):
   with self.assertRaisesRegex(ValueError,'ayrıntısı yüklenmedi'):scan.read('https://kariyerkapisi.gov.tr/IlanDetay?i=abc')

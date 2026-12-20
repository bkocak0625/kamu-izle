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
  with patch('scan.today','2026-12-20'),patch('scan.now',scan.datetime.fromisoformat('2026-12-20T12:00:00+03:00')),patch('scan.read',return_value=('Başvuru tarihleri 20.12.2026 / 09:00-16:00',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])):
   r=scan.inspect(('Kurum personel alım ilanı · 20.12.2026 17:00','https://test.gov.tr/ilan','Ankara','','2026-12-20','İŞKUR işçi'))[0][0]
   self.assertEqual(r['city'],'');self.assertEqual(r['sourceCity'],'Ankara');self.assertEqual(r['clock'],'16:00');self.assertTrue(r['verifiedDates'])
 def test_list_date_not_verified(self):
  with patch('scan.today','2026-12-20'),patch('scan.read',return_value=('Personel alım ilanı',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])):
   r=scan.inspect(('Büro personeli alım ilanı','https://test.gov.tr/ilan','Ankara','','2026-12-25','İŞKUR memur'))[0]
   self.assertEqual(r,[])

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


class ActiveAndInstitutionTests(unittest.TestCase):
 def test_active_only(self):
  at=scan.datetime.fromisoformat('2026-12-20T15:00:00+03:00')
  for a,b,c,f,expected in [
   ('2026-12-18','2026-12-22','',False,'active'),
   ('2026-12-21','2026-12-25','',False,'upcoming'),
   ('2026-12-01','2026-12-19','',False,'expired'),
   ('2026-12-01','2026-12-20','14:30',False,'expired'),
   ('2026-12-01','2026-12-20','16:00',False,'active'),
   ('2026-12-01','2026-12-20','',False,'unknown'),
   ('','2026-12-22','',False,'unknown'),
   ('2026-12-01','2026-12-22','',True,'unknown')]:
   self.assertEqual(scan.active_window(a,b,c,f,at),expected)
  self.assertEqual(scan.active_window('2026-12-20','2026-12-22','',False,at,'16:00'),'upcoming')
 def test_explicit_times(self):
  body='Başvurular 08/12/2026 tarihinde saat 09.00’da başlayacak olup, 22/12/2026 tarihinde saat 13:00’te sona erecektir.'
  self.assertEqual(dates(body),('2026-12-08','2026-12-22','13:00',False))
  self.assertEqual(scan.start_clock(body,'2026-12-08'),'09:00')
 def test_regulation_url(self):
  with patch('scan.read') as read:
   read.return_value=('Personel alım ilanı Başvuru tarihleri 19.12.2026-22.12.2026',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])
   self.assertEqual(scan.inspect(('Sözleşmeli Personel','https://pdb.alanya.edu.tr/idari-personel/atama-islemleri/sozlesmeli-personel/','','','','ALKÜ'))[0],[])
 def test_generic_link_filter(self):
  from lxml import html
  a=html.fromstring('<div><a href="/idari-personel/atama-islemleri/sozlesmeli-personel/">Sözleşmeli Personel</a><a href="/duyuru/alim">4/B Sözleşmeli Personel Alım İlanı</a></div>')
  self.assertEqual(len(list(scan.generic_links(a,'https://test.edu.tr/'))),1)
 def test_rss_plan_issuer_not_city(self):
  feed=[('Gazi Üniversitesi Rektörlüğü - 20 Adet Sözleşmeli Personel Alım İlanı','https://kariyerkapisi.gov.tr/IlanDetay?i=abc','','','')]
  sources={'Gazi Üniversitesi':'https://personel.gazi.edu.tr/','Ankara Üniversitesi':'https://personel.ankara.edu.tr/'}
  found={'Gazi Üniversitesi':[('20 adet sözleşmeli personel alım ilanı','https://personel.gazi.edu.tr/ilan','','','')],'Ankara Üniversitesi':[('20 adet sözleşmeli personel alım ilanı','https://personel.ankara.edu.tr/ilan','','','')]}
  plans,extra=scan.rss_plan(feed,sources,found,{})
  self.assertEqual(plans[feed[0][1]][:2],('Gazi Üniversitesi',['https://personel.gazi.edu.tr/ilan']))
 def test_generic_title_not_enough(self):
  self.assertFalse(scan.title_match('Gazi Üniversitesi Rektörlüğü - Sözleşmeli Personel Alım İlanı','Sözleşmeli Personel Alım İlanı','Gazi Üniversitesi'))
 def test_wrong_domain_seed_ignored(self):
  feed=[('Gazi Üniversitesi - Sözleşmeli Personel Alımı','https://kariyerkapisi.gov.tr/IlanDetay?i=abc','','','')]
  plans,extra=scan.rss_plan(feed,{'Gazi Üniversitesi':'https://gazi.edu.tr/'},{},{'seeds':{'abc':['Gazi Üniversitesi','https://ankara.edu.tr/ilan']}})
  self.assertFalse(extra)
 def test_upcoming_excluded(self):
  with patch('scan.today','2026-12-20'),patch('scan.read',return_value=('Başvuru tarihleri 25.12.2026-11.01.2027',0,[[['Unvan','Aranan Nitelikler'],['Büro personeli','Herhangi bir lisans mezunu olmak']]])):
   self.assertEqual(scan.inspect(('Kurum personel alım ilanı','https://test.gov.tr/ilan','','','','Kurum'))[0],[])

from unittest import TestCase
from unittest.mock import patch
from datetime import datetime
from positions import candidates, classify_position
from periods import period
import scan

class Live(TestCase):
 def test_dated_brackets(self):
  self.assertEqual(period("Başvuru Tarihleri: [15/12/2026] – [29/12/2026] Başvurular, başlangıç tarihinde saat 09:00 itibarıyla başlayıp bitiş tarihinde saat 13:00 'te sona erecektir."),('2026-12-15','2026-12-29','13:00',False,'09:00'))
 def test_labelled_date_dash_clock(self):
  self.assertEqual(period('Başvuru Başlangıç Tarihi: 24 Aralık 2026 – 09:00\nBaşvuru Bitiş Tarihi: 07 Ocak 2027 – 13:00'),('2026-12-24','2027-01-07','13:00',False,'09:00'))
 def test_enumerated_days(self):
  for value in ("21-22-23-24/12/2026","21-22-23-24 12/2026","21-22-23-24 Aralık 2026"):
   with self.subTest(value=value):
    self.assertEqual(period("Başvuru Tarihleri: "+value+" Saat: 17:00"),('2026-12-21','2026-12-24','17:00',False,''))
 def test_enumerated_days_repeated_closing(self):
  body="Başvuru Tarihleri: 21-22-23-24 12/2026. Başvuru Tarihleri: 21-22-23-24/12/2026. Başvurular online alınmayacak olup şahsen ilgili vakfa ilan tarihinin bitiş tarihi olan 21-22-23-24/12/2026 Saat: 17:00'ye kadar yüz yüze yapılacaktır."
  self.assertEqual(period(body),('2026-12-21','2026-12-24','17:00',False,''))
  self.assertEqual(scan.active_window(*period(body)[:4],datetime.fromisoformat('2026-12-21T15:00:00')),'active')
 def test_invalid_enumerated_days(self):
  for value in ("21-23-24/12/2026","29-30-31/02/2026","24-23-22/12/2026"):
   with self.subTest(value=value):
    self.assertFalse(period("Başvuru Tarihleri: "+value)[0])
 def test_enumerated_days_not_exam(self):
  self.assertFalse(period("İlan tarihleri: 21-22-23-24/12/2026 sözlü sınav 21-22-23-24/12/2026")[0])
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
 def test_parenthesized_hours(self):
  self.assertEqual(period('Adaylar başvurularını 21/12/2026 (09:00) – 31/12/2026 (23:59) tarihleri arasında yapabilirler.'),('2026-12-21','2026-12-31','23:59',False,'09:00'))
 def test_office_departments(self):
  self.assertIsNone(classify_position('Büro Personeli','En az dört yıllık eğitim veren İktisat, Siyasal Bilgiler, İşletme, İşletme ve Yönetim Bilimleri, İktisadi ve İdari Bilimler fakültelerinin lisans programlarından mezun olmak.'))
 def test_all_positions(self):
  r=classify_position('Memur','Herhangi bir lisans mezunu olmak','Tüm pozisyonlar için 2026 KPSS P3 puan türünden en az 74,12345 puan gereklidir.')
  self.assertEqual(r['limits'],{'3':74.12345})
 def test_no_cross_score(self):
  r=classify_position('Memur','Herhangi bir lisans mezunu olmak','Mühendis 2026 KPSS P3 en az 84 puan.')
  self.assertFalse(r['limits'])
 def test_equivalent_degree(self):
  r=classify_position('Büro Personeli','Üniversitelerin dört yıllık lisans programlarının herhangi birinden mezun olmak')
  self.assertEqual(r['kind'],'İdari')
 def test_evidence(self):
  self.assertFalse(scan.detail_match('Kurum - 5 büro personeli',dict(dates=False,headline='5 buro personeli',title='5 büro personeli'),'Kurum'))
 def test_cancel_earlier(self):
  self.assertFalse(scan.correction_related('8 Aralık 2026 Personel alımı','20 Ekim 2026 Personel alımı iptali','Kurum'))
 def test_content_cache(self):
  import tempfile,os
  with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'KAMU_CACHE':tmp}), patch('scan.pdf',return_value='duyuru metni') as read:
   for b in [b'original',b'original',b'changed']:scan.extract_pdf(b)
   self.assertEqual(read.call_count,2)
 def test_same_day_timer(self):
  now=datetime.fromisoformat('2026-12-21T07:37:00')
  for end,closing,opening,conflict,expected in [
   ('2026-12-21','13:00','09:00',False,True),
   ('2026-12-21','09:00','09:00',False,False),
   ('2026-12-21','','09:00',False,False),
   ('2026-12-22','','14:00',False,True),
   ('2026-12-22','','14:00',True,False),
   ('2026-12-22','','29:00',False,False),
   ('2026-12-22','','',False,False)]:
   self.assertEqual(scan.later_today('2026-12-21',end,closing,conflict,now,opening),expected)
 def test_portal_variants(self):
  original='https://kariyerkapisi.gov.tr/IlanDetay?i=ab-cd'
  other='https://kariyerkapisi.gov.tr/Ilanlar/UyeIlanDetay?ref=1&amp;i=AB-CD'
  self.assertEqual(scan.portal_links(original+' '+other),{original})
  self.assertFalse(scan.portal_links(other.replace('tr/','tr.example.com/')))
 def test_authorized_attachment(self):
  parent='https://www.ytb.gov.tr/haberler/ilan'
  url='https://dkp.blob.core.windows.net/kurumsal-multimedia/ilan.pdf'
  self.assertTrue(scan.ytb_attachment(parent,url))
  self.assertFalse(scan.ytb_attachment('https://example.gov.tr/',url))
  self.assertFalse(scan.ytb_attachment(parent,url.replace('ilan','..%2Filan')))
  self.assertFalse(scan.ytb_attachment(parent,url.replace('.net/','.net.example.org/')))
  self.assertFalse(scan.ok(url))
 def test_reserve_list(self):
  self.assertFalse(scan.recruitment_title('Sözleşmeli Personel Alım İlanı (10.Yedek Liste)'))
  self.assertTrue(scan.recruitment_title('Sözleşmeli Personel Alım İlanı'))
 def test_temp_error(self):
  self.assertIn('503',scan.reason(scan.requests.exceptions.RetryError('too many 503 error responses')))
 def test_generalized_search(self):
  table=[['Unvan','Nitelik Kodu','İl','KPSS Puan Türü','KPSS Taban Puanı'],['Memur','4001','Ankara','P3','90'],['Rehberlik Uzmanı','4133','Antalya','P3','80'],['Psikolog','4131','Eskişehir','P3','60']]
  found=candidates('Personel alım ilanı','2024 KPSS sınavı', [table],exam_year=None,generalized=True)
  self.assertEqual([(r[0]['kind'],r[3]) for r in found],[('İdari','Ankara'),('PDR','Antalya')])
  self.assertEqual([r[0]['limits'] for r in found],[{'3':90.0},{'3':80.0}])
 def test_generalized_sydv(self):
  body='i Meslek Adı: Koordinatör Açık İş Sayısı: 1\nÇalışma Adresi: Zonguldak Merkez\nPsikolojik danışmanlık ve rehberlik\nalanından lisans mezunu olmak; 2026 KPSS P3 en az 70; B sınıfı ehliyet'
  rows=candidates('SYDV işçi alımı',body,[],exam_year=None,generalized=True)
  self.assertEqual(len(rows),1)
  self.assertIn('Ehliyet',rows[0][0]['checks'])
 def test_city_evidence(self):
  self.assertEqual(scan.job_location('Sınav yeri: Ankara\nBaşvuru adresi: Antalya'),('',''))
  self.assertEqual(scan.job_location('Çalışma Adresi: Zonguldak Merkez'),('Zonguldak',''))
  self.assertEqual(scan.job_location('', 'Kepez / Antalya')[0],'Antalya')
  self.assertEqual(scan.job_location('', 'Ankara ve Antalya'),('',''))
 def test_explicit_delivery_deadline(self):
  self.assertEqual(period("Başvurular 18.12.2026-28.12.2026 tarihleri arasında yapılacak olup gerekli evrak 28.12.2026 Pazartesi günü saat 17.30’a kadar elden teslim edilecektir.")[:4],('2026-12-18','2026-12-28','17:30',False))
 def test_iskur_target_and_all_rows(self):
  ank='<div><h3>Ankara iline ait İlanlar</h3><table><tr data-file-url="/a.pdf"><td>25.12.2026 00:00</td><td>İlan A</td></tr><tr data-file-url="/b.pdf"><td>26.12.2026 17:30</td><td>İlan B</td></tr></table></div>'
  ant='<div><h3>Antalya iline ait İlanlar</h3>Antalya iline ait ilan bulunamadı.</div>'
  esk='<div><h3>Eskişehir iline ait İlanlar</h3><table><tr data-file-url="/c.pdf"><td>27.12.2026 17:30</td><td>İlan C</td></tr></table></div>'
  with patch('scan.get',side_effect=[ank.encode(),ant.encode(),esk.encode()]) as get,patch('iskur_index.save_catalog'):
   rows=list(scan.links('İŞKUR işçi','https://www.iskur.gov.tr/ilanlar/',[]))
  self.assertEqual([r[2] for r in rows],['Ankara','Ankara','Eskişehir'])
  self.assertEqual(rows[0][4],'2026-12-24')
  self.assertEqual(get.call_count,3)
  self.assertIn('idId=ankara',get.call_args_list[0].args[0])
 def test_three_city_location(self):
  self.assertEqual(scan.target_place('Çalışma Adresi: Mihalgazi'),('Eskişehir','Mihalgazi'))
  self.assertEqual(scan.target_place('Başvuru yeri: Ankara'),('',''))
  self.assertEqual(scan.target_place('Çalışma Adresi: Kepez / Antalya'),('Antalya','Kepez'))
  self.assertEqual(scan.target_place('Çalışma Adresi: Gölbaşı'),('',''))
  self.assertEqual(scan.target_place('Çalışma Adresi: Gölbaşı',sourcecity='Ankara'),('Ankara','Gölbaşı'))
 def test_any_bachelor_role(self):
  r=classify_position('Çağrı Merkezi Görevlisi','Herhangi bir lisans programından mezun olmak; 2025 KPSS P3 en az 90',exam_year=None,generalized=True)
  self.assertEqual(r['kind'],'İdari')
  self.assertIsNone(classify_position('Psikolog','Psikoloji lisans mezunu olmak',exam_year=None,generalized=True))


class Reliability(TestCase):
 def test_new_issuer_routes_are_official(self):
  import json
  from pathlib import Path
  r=json.loads(Path('rss_routes.json').read_text())
  feed=[(name+' - Personel alımı','https://kariyerkapisi.gov.tr/IlanDetay?i='+guid,'','','') for guid,(name,url) in r['seeds'].items()]
  sources=scan.register_rss_sources(json.loads(Path('sources.json').read_text()),feed,[],r)
  for name in ['Şırnak Üniversitesi','Vakıflar Genel Müdürlüğü','Uşak Üniversitesi','Gebze Teknik Üniversitesi','Devlet Hava Meydanları İşletmesi Genel Müdürlüğü','Malatya Turgut Özal Üniversitesi','Tekirdağ Büyükşehir Belediyesi']:
   self.assertIn(name,sources)
   for issuer,url in r['seeds'].values():
    if issuer==name:
     self.assertTrue(scan.ok(url))
     self.assertEqual(scan.source_domain(sources[name]),scan.source_domain(url))
  self.assertEqual(scan.issuer('TEKİRDAĞ BÜYÜKŞEHİR BELEDİYE BAŞKANLIĞI - Memur',sources,r['aliases']),'Tekirdağ Büyükşehir Belediyesi')

 def test_table_codes_are_isolated(self):
  t=[['Unvan','Başvuru Kodu','Nitelik Kodu','Özel Şartlar','Görev İli'],['Memur','4001','','','Ankara'],['Eğitici','X','4133','Deneyim','Antalya'],['Memur','Y','4001','Sertifika','Ankara']]
  found=candidates('Personel alımı','', [t],exam_year=None,generalized=True)
  self.assertEqual([(r[0]['kind'],r[1],r[3]) for r in found],[('PDR','X','Antalya'),('İdari','Y','Ankara')])
 def test_scope(self):
  for label in ['P.D.R. lisans mezunu olmak','Psikolojik Danışmanlık / Rehberlik lisans mezunu','Alan ayrımı yapılmaksızın lisans mezunu olmak','Lisans programlarının herhangi birinden mezun olmak']:
   with self.subTest(label=label):self.assertIsNotNone(classify_position('Memur',label))
  for label in ['Psikoloji lisans mezunu','4001 hariç','İktisat Fakültesinin lisans programlarının herhangi birinden mezun olmak','PDR mezunu olmayan']:
   with self.subTest(label=label):self.assertIsNone(classify_position('Memur',label))
 def test_workplace(self):
  self.assertEqual(scan.target_place('Görev yapacağı il – Eskişehir'),('Eskişehir',''))
  self.assertEqual(scan.target_place('Görev yeri: Kepez / Mihalgazi'),('',''))
  self.assertEqual(scan.target_place('Başvuru adresi: Ankara'),('',''))
  self.assertEqual(scan.target_place('Sınav yeri: Ankara\nÇalışılacak yer: Alanya'),('Antalya','Alanya'))
 def test_position_id_per_location(self):
  t=[['Unvan','Başvuru Kodu','Nitelik Kodu','Görev İli'],['Memur','A','4001','Ankara'],['Memur','A','4001','Antalya']]
  with patch('scan.read',return_value=('Başvurular 10.12.2026 - 31.12.2026',0,[t])),patch('scan.today','2026-12-25'):
   rows=scan.inspect(('Personel Alımı','https://example.gov.tr/ilan','','','','Kurum'))[0]
  self.assertEqual(len({r['id'] for r in rows}),2)
 def test_directory_clock(self):
  title='Örnek · 08.01.2027 17:00'
  self.assertEqual(scan.iskur_clock(title,'2027-01-08'),'17:00')
  self.assertFalse(scan.iskur_clock(title,'2027-01-09'))
  self.assertFalse(scan.iskur_clock(title.replace('17:00','00:00'),'2027-01-08'))
  body='Başvuru tarihleri: 29.12.2026 - 08.01.2027\nMeslek Adı: Eğitici Açık İş Sayısı: 1\nÇalışma Adresi: Kepez / Antalya\nAranan Nitelikler\nPDR lisans mezunu olmak'
  item=(title,'https://www.iskur.gov.tr/medya/xyz.pdf','Antalya','','2027-01-08','İŞKUR işçi')
  with patch('scan.today','2026-12-30'),patch('scan.read',return_value=(body,0,[])):
   row=scan.inspect(item)[0][0]
   self.assertEqual(row['clock'],'17:00')
   self.assertNotIn('17:00',row['title'])
  with patch('scan.today','2026-12-30'),patch('scan.read',return_value=(body.replace('08.01.2027','08.01.2027 saat 16:00'),0,[])):
   row=scan.inspect(item)[0][0]
   self.assertTrue(row['recheckReason'])
   self.assertEqual(row['clock'],'16:00')
 def test_dates_after_range(self):
  self.assertEqual(period('29.12.2026 ile 08.01.2027 tarihleri arasında başvuru yapılabilir.')[:2],('2026-12-29','2027-01-08'))
  self.assertFalse(period('29.12.2026 ile 08.01.2027 tarihleri arasında mülakat yapılacaktır.')[0])
 def test_gazette_requires_fresh_confirmation(self):
  import tempfile,os
  url='https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/12/20261224-4-15.pdf'
  calls=[]
  def get(u,c):
   calls.append(c.copy())
   if len(calls)==1:
    c['etag']='"v1"';return b'%PDF-1'
   if len(calls)==2:return None
   if len(calls)==3:raise TimeoutError()
   return b'%PDF-2'
  with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'KAMU_CACHE':tmp}),patch('scan.raw_get',side_effect=get),patch('scan.pdf',side_effect=['first','next']) as extract:
   self.assertEqual(scan.read_gazette(url)[0],'first')
   self.assertEqual(scan.read_gazette(url)[0],'first')
   self.assertEqual(calls[1]['headers'],{'If-None-Match':'"v1"'})
   with self.assertRaises(TimeoutError):scan.read_gazette(url)
   self.assertEqual(scan.read_gazette(url)[0],'next')
   self.assertEqual(extract.call_count,2)
 def test_recognize_index_not_navigation(self):
  u='https://www.example.gov.tr/'
  links=''.join(f'<a href="/DuyuruDetay.aspx?q={i}">Duyurular ve açıklamalar {i}</a>' for i in range(3))
  self.assertTrue(scan.visible_announcement_list(scan.doc(links.encode()),u))
  self.assertFalse(scan.visible_announcement_list(scan.doc(links.replace('?q=', '?x=').encode()),u))
 def test_role_keywords(self):
  self.assertTrue(scan.recruitment_title('Psikolojik Danışman alınacaktır'))
  self.assertFalse(scan.recruitment_title('Personel alımı sıkça sorulan sorular'))
  self.assertTrue(scan.change_title('Personel alımı iptal edilmiştir'))
 def test_new_portal_headlines(self):
  for title in ('Kadrolu Psikolog Alım İlanı','Kadrolu Avukat İlanı','Kadrolu Elektronik Haberleşme Teknikeri Alım İlanı'):
   self.assertTrue(scan.recruitment_title(title))
  self.assertFalse(scan.recruitment_title('Kadrolu Psikolog Alım İlanı sınav sonuçları'))
  self.assertIsNone(classify_position('Psikolog','Psikoloji bölümü lisans mezunu olmak',generalized=True))
 def test_application_label_after_clocks(self):
  body="12.01.2027 tarihinde saat 09.00’da başlayıp 25.01.2027 tarihinde saat 16.30’da sona erecek başvuru süresi içinde"
  self.assertEqual(period(body),('2027-01-12','2027-01-25','16:30',False,'09:00'))
  self.assertFalse(period(body.replace('başvuru süresi','mülakat süresi'))[0])

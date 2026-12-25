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

class KariyerRecoveryTests(unittest.TestCase):
 def setUp(self):
  self.name='Munzur Üniversitesi'
  self.rss='https://kariyerkapisi.gov.tr/IlanDetay?i=abc'
  self.title=self.name+' Rektörlüğü - 20 Adet Sözleşmeli Büro Personeli Alımı'
  self.seed='https://www.munzur.edu.tr/duyurular/ilan'
  self.alt='https://personel.munzur.edu.tr/duyurular/ilan'
  self.sources={self.name:'https://www.munzur.edu.tr/'}
  self.meta=dict(title='20 Adet Sözleşmeli Büro Personeli Alımı',headline='20 adet sozlesmeli buro personeli alimi',dates=True,criteria=True,missing=0,links=set(),start='2026-12-21',end='2027-01-04',clock='17:00')
 def test_register_only_known_active_issuers(self):
  registry={'institutions':{self.name:self.sources[self.name],'Başka Üniversite':'https://example.edu.tr/','Geçersiz Kurum':'https://example.com/'}}
  feed=[(self.title,self.rss,'','',''),('Geçersiz Kurum - İlan',self.rss,'','','')]
  sources=scan.register_rss_sources({},feed,[],registry)
  self.assertEqual(sources,self.sources)
  p,e=scan.rss_plan(feed[:1],sources,{},dict(seeds={'abc':[self.name,self.seed]}))
  self.assertEqual(p[self.rss],(self.name,[self.seed],'seed'))
  self.assertIn(self.seed,e)
 def test_exact_backlink_on_subdomain(self):
  meta={self.alt:('Personel Daire Başkanlığı',dict(self.meta,links={self.rss}))}
  self.assertEqual(scan.resolve_rss(self.name,self.rss,self.title,[self.seed],'seed',self.sources,meta,set()),[self.alt])
 def test_seed_failure_uses_complete_title_evidence(self):
  meta={self.alt:(self.name,self.meta)}
  self.assertEqual(scan.resolve_rss(self.name,self.rss,self.title,[self.seed],'seed',self.sources,meta,set()),[self.alt])
  other='https://www.other.edu.tr/ilan'
  self.assertEqual(scan.resolve_rss(self.name,self.rss,self.title,[self.seed],'seed',self.sources,{other:(self.name,self.meta)},set()),[self.seed])
 def test_correction_not_bypassed(self):
  self.assertEqual(scan.resolve_rss(self.name,self.rss,self.title,[self.seed],'seed',self.sources,{self.alt:(self.name,self.meta)},{self.seed}),[self.seed])
 def test_conflicting_guid_not_bypassed(self):
  meta={self.seed:(self.name,dict(self.meta,links={'https://kariyerkapisi.gov.tr/IlanDetay?i=dead'})),self.alt:(self.name,self.meta)}
  self.assertEqual(scan.resolve_rss(self.name,self.rss,self.title,[self.seed],'seed',self.sources,meta,set()),[self.seed])
 def test_alternative_index_only_same_official_domain(self):
  primary=self.sources[self.name]
  with patch('scan.discover',side_effect=[(self.name,{'count':0,'error':'Zaman aşımı'},[]),(self.name,{'count':1,'error':''},[(self.title,self.alt,'','','')])]) as get:
   _,st,rows=scan.discover_rss_indexes((self.name,primary),{self.name:['https://example.edu.tr/',self.alt]})
  self.assertEqual(st['alternateIndex'],self.alt)
  self.assertEqual(len(rows),1); self.assertEqual(get.call_count,2)
 def test_transient_retry_and_no_403_retry(self):
  failure=lambda reason:([],False,0,{'error':reason})
  success=([],True,0,self.meta)
  with patch('scan.safe_inspect',side_effect=[failure('Zaman aşımı'),success]) as p,patch('scan.time.sleep'):
   self.assertEqual(scan.safe_inspect_rss((self.title,self.seed)),success);self.assertEqual(p.call_count,2)
  with patch('scan.safe_inspect',return_value=failure('HTTP 403')) as p:
   scan.safe_inspect_rss((self.title,self.seed));p.assert_called_once()
 def test_failed_index_recovery_is_bounded_and_respects_denials(self):
  pair=(self.name,self.sources[self.name]);item=(self.title,self.alt,'','','')
  failed=(self.name,{'count':0,'error':'Zaman aşımı'},[])
  with patch('scan.discover',return_value=(self.name,{'count':1,'error':''},[item])) as d:
   _,status,rows=scan.retry_discovery(pair,failed)
   self.assertEqual(rows,[item]);self.assertEqual(status['indexRecovered'],1);d.assert_called_once_with(pair)
  for label in ('HTTP 403','HTTP 429','HTTP 404','Sertifika doğrulanamadı'):
   with patch('scan.discover') as d:
    first=(self.name,{'count':0,'error':label},[])
    self.assertEqual(scan.retry_discovery(pair,first),first);d.assert_not_called()
 def test_nonempty_index_still_searches_for_missing_rss_title(self):
  other=('Başka bir personel alımı',self.seed,'','','')
  target=(self.title,self.alt,'','','')
  with patch('scan.discover',side_effect=[(self.name,{'count':1,'error':''},[other]),(self.name,{'count':1,'error':''},[target])]) as d:
   _,st,found=scan.discover_rss_indexes((self.name,self.sources[self.name]),{self.name:[self.alt]}, {self.name:[self.title]})
  self.assertEqual(found,[other,target]);self.assertEqual(st['count'],2)
 def test_trusted_copy_and_conflicting_dates(self):
  meta={self.alt:(self.name,self.meta)}
  args=(self.name,self.rss,self.title,[self.seed,self.alt],'seed',self.sources)
  self.assertEqual(scan.resolve_rss(*args,meta,set(),[self.alt]),[self.alt])
  meta[self.seed]=(self.name,dict(self.meta,end='2027-01-05'))
  self.assertEqual(scan.resolve_rss(*args,meta,set(),[self.alt]),[self.seed,self.alt])
  self.assertEqual(scan.resolve_rss(*args,meta,{self.alt},[self.alt]),[self.alt])
 def test_delayed_retry_only_transient_rss(self):
  one=(self.title,self.seed);two=(self.title,self.alt)
  results={self.seed:([],False,0,{'error':'Zaman aşımı'}),self.alt:([],False,0,{'error':'HTTP 403'})}
  with patch('scan.rss_retry',return_value=([],True,0,self.meta)) as d:
   retried,recovered=scan.recover_rss_documents(results,[one,two],{self.seed:one,self.alt:two})
  self.assertEqual(retried,{self.seed});self.assertEqual(recovered,retried);d.assert_called_once_with(one)
 def test_explicit_application_clock_suffixes(self):
  body="Yarışma sınavı için başvurular, 14 Aralık 2026 Pazartesi günü saat 09.00dan, 31 Aralık 2026 Perşembe günü saat 17.00a kadar, Kariyer Kapısı platformu üzerinden elektronik ortamda yapılacaktır."
  self.assertEqual(scan.period(body),('2026-12-14','2026-12-31','17:00',False,'09:00'))
  self.assertEqual(scan.period(body.replace('başvurular','mülakatlar'))[:2],('',''))
 def test_gazette_exact_route_and_reject_wrong_issuer(self):
  v='https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/12/20261215-4-14.pdf'
  route={'gazette':{'abc':[self.name,v,'Munzur Üniversitesi','Sözleşmeli Büro Personeli Alım İlanı']}}
  meta=dict(self.meta,issuerHead='munzur universitesi rektorlugunden sozlesmeli buro personeli alim ilani',headline='munzur universitesi rektorlugunden sozlesmeli buro personeli alim ilani')
  docs={v:('Resmî Gazete 15.12',meta)}
  self.assertEqual(scan.gazette_choice(self.name,self.rss,self.title,route,docs,set()),[v])
  self.assertFalse(scan.gazette_choice(self.name,self.rss,self.title,route,docs,{v}))
  bad={v:('Resmî Gazete 15.12',dict(meta,issuerHead='baska universite'))}
  self.assertFalse(scan.gazette_choice(self.name,self.rss,self.title,route,bad,set()))
  bad={v:('Resmî Gazete 15.12',dict(meta,links={'https://kariyerkapisi.gov.tr/IlanDetay?i=dead'}))}
  self.assertFalse(scan.gazette_choice(self.name,self.rss,self.title,route,bad,set()))
 def test_gazette_conflict_and_no_duplicate_download(self):
  v='https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/12/20261215-4-14.pdf'
  registry={'gazette':{'abc':[self.name,v,'Munzur Üniversitesi','Sözleşmeli Büro Personeli Alım İlanı']}}
  plans={self.rss:(self.name,[self.seed],'seed')}
  items={scan.identity(v):('Kurum',v,'','','','Resmî Gazete 15.12')}
  scan.add_gazette_items(items,plans,registry,{},self.sources)
  self.assertEqual(len(items),1)
  docs={v:('Resmî Gazete 15.12',self.meta),self.seed:(self.name,dict(self.meta,end='2027-01-05'))}
  self.assertEqual(scan.cross_source_conflict(self.rss,self.name,[self.seed],registry,docs,set()),{v,self.seed})
  self.assertEqual(scan.cross_source_conflict(self.rss,self.name,[self.seed],registry,{}, {self.seed}),{v,self.seed})
 def test_gazette_generic_head_no_match(self):
  self.assertFalse(scan.gazette_head_match(self.name+' - Personel alımı','munzur universitesi sozlesmeli personel alimi',self.name))
  self.assertTrue(scan.gazette_head_match(self.name+' - Sözleşmeli Bilişim Personeli Yazılım Uzmanı Alımı','munzur universitesi bilisim yazilim uzmani alim',self.name))
 def test_application_range_repeated_label(self):
  self.assertEqual(scan.period('Sınav başvuruları 17/12/2026 tarihinde başlayacak ve başvurular 04/01/2027 tarihi saat 15:00’da sona erecektir.'),('2026-12-17','2027-01-04','15:00',False,''))
 def test_central_condition_does_not_exclude_independent_recruitment(self):
  body='Personel alım ilanı. Merkezi yerleştirme sonucu herhangi bir kadroya yerleştirilmemiş olmak.'
  self.assertFalse(scan.central_notice('Kurum personel alımı',body))
  self.assertTrue(scan.central_notice('Kurum ilanı','ÖSYM tarafından yerleştirme yapılacaktır.'))
  self.assertTrue(scan.central_notice('KPSS-2026/2 tercih kılavuzu',body))
 def test_municipal_slug_no_result_or_navigation(self):
  a=scan.doc(b'<article><a href="/duyurular/personel-alim-ilani">Detay</a><a href="/duyurular/memur-alim-ilani">Basvuru sonuclari</a><a href="/duyurular/">Duyurular</a></article>')
  self.assertEqual([v for _,v,*_ in scan.generic_links(a,'https://test.bel.tr/')],['https://test.bel.tr/duyurular/personel-alim-ilani'])
 def test_extensionless_attachments_require_context(self):
  self.assertTrue(scan.labelled_attachment('https://personel.munzur.edu.tr/Eklenti/125','İlan Metni',self.seed))
  self.assertFalse(scan.labelled_attachment('https://personel.munzur.edu.tr/duyuru/125','İlan Metni',self.seed))
  self.assertFalse(scan.labelled_attachment('https://external.edu.tr/dosya/125','İlan Metni',self.seed))
 def test_relative_pdf_attachment_uses_official_base(self):
  parent='https://example.edu.tr/duyuru/2026'
  page=b'<html><head><base href="https://example.edu.tr/"></head><body><article><p>Personel alim duyurusu. Basvuru sartlari ve tarihler asagidaki resmi ilan ekinde belirtilmektedir.</p><a href="indir/official.pdf-123">Indir</a></article></body></html>'
  def fetch(u):
   if u==parent:return page
   if u=='https://example.edu.tr/indir/official.pdf-123':return b'%PDF test'
   raise AssertionError(u)
  with patch('scan.get',side_effect=fetch),patch('scan.extract_pdf',return_value=('Asil belge',0,[])):
   body,miss,_=scan.read(parent)
   self.assertIn('Asil belge',body);self.assertEqual(miss,0)
  scan.read.cache_clear()


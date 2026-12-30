import re,json,subprocess as sp,tempfile,os,hashlib,sys,threading
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urljoin,urlparse,quote,urlencode,urldefrag,parse_qs
from concurrent.futures import ThreadPoolExecutor
from lxml import html, etree
from documents import html_tables, office, pdf_tables
import iskur_http
import iskur_index
import iskur_queue
from positions import candidates, ROLE, central_notice
from periods import dates,period,D
from rules import norm,date,publication,classify,candidate_title,SKIP,NONJOB,MONTHS,RECRUIT
now=datetime.now(ZoneInfo('Europe/Istanbul'))
today=now.date().isoformat()
recent=(now-timedelta(days=30)).date().isoformat()
def ok(u):
 h=urlparse(u)
 host=h.hostname or ''
 return h.scheme=='https' and not h.username and not h.password and (host.endswith(('.gov.tr','.bel.tr','.edu.tr')) or host in ('ankaraka.org.tr','www.ankaraka.org.tr','ika.org.tr','www.ika.org.tr'))
import time
from functools import lru_cache
from collections import Counter
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from threading import local, BoundedSemaphore
from urllib.parse import unquote
from datetime import date as Day
local_state=local()
gazette_gate=BoundedSemaphore(3)
iskur_gate=BoundedSemaphore(1)
def raw_get(u,conditional=None):
 if not ok(u):raise ValueError('Resmî alan adı değil')
 if not hasattr(local_state,'session'):
  session=requests.Session()
  session.headers['User-Agent']='KamuIzle/5.0 (public recruitment announcements)'
  session.mount('https://',HTTPAdapter(max_retries=Retry(total=1,connect=1,read=1,backoff_factor=0.6,status_forcelist=[502,503,504],respect_retry_after_header=False)))
  local_state.session=session
 for hop in range(6):
  if not ok(u):raise ValueError('Resmî olmayan yönlendirme')
  headers={'Referer':'https://kamuilan.sbb.gov.tr/'} if urlparse(u).hostname=='kamuilan.sbb.gov.tr' and '/ilanDetay.aspx' in u else {}
  if conditional is not None and hop==0:headers.update(conditional.get('headers',{}))
  with local_state.session.get(u,headers=headers,stream=True,allow_redirects=False,timeout=getattr(local_state,'rss_timeout',(9,22))) as r:
   if r.is_redirect:
    u=urljoin(u,r.headers['Location']);continue
   r.raise_for_status()
   if conditional is not None and hop==0:
    if r.status_code==304 and headers:return None
    if r.status_code==200:conditional['etag']=r.headers.get('ETag','')
   buf=bytearray()
   for c in r.iter_content(65536):
    buf.extend(c)
    if len(buf)>25000000:raise ValueError('Belge 25 MB sınırını aşıyor')
   return bytes(buf)
 raise ValueError('Yönlendirme sınırı')
def get(u):
 if source_domain(u)=='resmigazete.gov.tr':
  with gazette_gate:return raw_get(u)
 if source_domain(u)=='iskur.gov.tr':
  with iskur_gate:return iskur_http.fetch_index(u) if "/ilanlar/" in urlparse(u).path else iskur_http.fetch(u)
 return raw_get(u)
def doc(b):
 try:return html.fromstring(b.decode('utf-8-sig'))
 except UnicodeDecodeError:return html.fromstring(b.decode('cp1254','replace'))
def txt(a):return ' '.join(' '.join(a.itertext()).split())
def pdf(b):
 with tempfile.TemporaryDirectory() as d:
  f=Path(d)/'in.pdf';f.write_bytes(b)
  raw=sp.check_output(['pdftotext','-layout',str(f),'-'],timeout=40,stderr=sp.DEVNULL).decode(errors='replace')
  pages=raw.split('\f')
  if not pages[-1].strip():pages.pop()
  if len(pages)>250:raise ValueError('250 sayfadan uzun belge')
  for n,page in enumerate(pages,1):
   if len(pages)>50 and not page.strip() and not any(x.strip() for x in pages):raise ValueError("Uzun taranmış belge için elle kontrol gerekli")
   if len(re.sub(r'\s+','',page))>=160:continue
   # OCR individual scanned pages even when the first page has a text header.
   sp.run(['pdftoppm','-f',str(n),'-l',str(n),'-singlefile','-scale-to','2200','-gray',str(f),d+'/page'],timeout=35,check=True,stderr=sp.DEVNULL)
   ocr=sp.check_output(['tesseract',d+'/page.pgm','stdout','-l','tur+eng'],timeout=50,stderr=sp.DEVNULL).decode()
   if len(ocr.strip())<100:
    alt=sp.check_output(['tesseract',d+'/page.pgm','stdout','-l','tur+eng','--psm','6'],timeout=50,stderr=sp.DEVNULL).decode()
    if len(alt.strip())>len(ocr.strip()):ocr=alt
   if len(ocr.strip())>len(page.strip()):pages[n-1]=ocr
  t='\n'.join(pages)
  if len(t.strip())<100:raise ValueError('PDF metni okunamadı')
  return t
def render(u):
 from playwright.sync_api import sync_playwright
 with sync_playwright() as pw:
  br=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
  try:
   page=br.new_page()
   if os.getenv('KAMU_HTTP_RENDER'):
    def deliver(route):
     req=route.request
     if req.resource_type in ('image','media','font','stylesheet') or not ok(req.url) or source_domain(req.url)!=source_domain(u):
      route.abort();return
     if 'antalya.bel.tr/tr/duyurular' in u and req.resource_type=='script' and not re.search(r'/(?:jquery|vue.global|site|PanelJs|moment(?:-with-locales)?)\.js',req.url):
      route.abort();return
     try:
      if req.method=='POST' and u=='https://www.antalya.bel.tr/tr/duyurular' and req.url=='https://www.antalya.bel.tr/tr/seolink/VueData/GetVueData':
       if 'announcement_date' not in (req.post_data or ''):route.abort();return
       response=local_state.session.post(req.url,data=req.post_data_buffer,headers={'Content-Type':req.headers.get('content-type','application/json'),'Referer':u,'Origin':'https://www.antalya.bel.tr','X-Requested-With':'XMLHttpRequest'},allow_redirects=False,timeout=12)
       response.raise_for_status()
       route.fulfill(body=response.content,content_type='application/json');return
      if req.method!='GET':route.abort();return
      data=get(req.url)
      mime={'script':'application/javascript','document':'text/html'}.get(req.resource_type,'application/json')
      route.fulfill(body=data,content_type=mime+';charset=utf-8')
     except Exception:route.abort()
    page.route('**/*',deliver)
   response=page.goto(u,wait_until='domcontentloaded',timeout=25000)
   if response and response.status>=400:raise ValueError('HTTP '+str(response.status))
   try:
    if 'kariyerkapisi.gov.tr' in u and 'ilandetay' in u.lower():
     page.wait_for_function("document.title.trim() !== 'Kariyer Kapısı' && document.body.innerText.length > 250",timeout=14000)
    elif source_domain(u)=='tcdd.gov.tr':
     page.wait_for_function("document.body.innerText.length > 350 && !document.body.innerText.includes('without JavaScript')",timeout=18000)
    elif 'antalya.bel.tr/tr/duyurular' in u:page.wait_for_selector('a[href*="/tr/duyuru-detay/"]',timeout=18000)
    else:page.wait_for_load_state('networkidle',timeout=12000)
   except Exception:pass
   return doc(page.content().encode())
  finally:br.close()
def cached_text(path):
 import gzip
 try:
  with gzip.open(path,'rt',encoding='utf8') as f:body,tables=json.load(f)
  if isinstance(body,str) and body.strip() and isinstance(tables,list):
   path.touch()
   return body,0,tables
 except (ValueError,OSError,EOFError,TypeError):pass
 return None

def read_gazette(u):
 # Only a fresh HTTP 304 for this exact URL can authorize reuse. Never serve
 # a stale PDF on timeout, a changed body, a redirect or a missing file.
 root=Path(os.environ.get('KAMU_CACHE','.kamu-cache'))
 ref=root/'gazette'/(hashlib.sha256(u.encode()).hexdigest()+'.json')
 cond={};cached=None
 try:
  info=json.loads(ref.read_text())
  if info['url']==u and iskur_http.strong(info['etag']) and re.fullmatch('[0-9a-f]{64}',info['sha']):
   cached=cached_text(root/(info['sha']+'.json.gz'))
   if cached:cond['headers']={'If-None-Match':info['etag']}
 except (OSError,ValueError,KeyError,TypeError):pass
 with gazette_gate:b=raw_get(u,cond)
 if b is None and cached:
  try:ref.touch()
  except OSError:pass
  return cached
 if not b or not b.startswith(b'%PDF'):raise ValueError('Resmî Gazete PDF doğrulanamadı')
 result=extract_pdf(b)
 if not result[1] and iskur_http.strong(cond.get('etag')):
  try:
   ref.parent.mkdir(parents=True,exist_ok=True)
   tmp=ref.with_suffix('.'+str(threading.get_ident()))
   tmp.write_text(json.dumps(dict(url=u,etag=cond['etag'],sha=hashlib.sha256(b).hexdigest())))
   tmp.replace(ref)
  except OSError:pass
 else:
  try:ref.unlink(missing_ok=True)
  except OSError:pass
 return result

def extract_pdf(b):
 # Cache only extracted text and tables. The original is fetched each run.
 import gzip
 root=Path(os.environ.get('KAMU_CACHE','.kamu-cache'))
 path=root/(hashlib.sha256(b).hexdigest()+'.json.gz')
 if path.exists():
  hit=cached_text(path)
  if hit and (hit[2] or re.search(ROLE,norm(hit[0])) or not re.search(r'\b(?:4001|4133|pdr)\b|herhangi bir lisans|psikolojik danis',norm(hit[0]))):return hit
 body=pdf(b);tables=[];miss=0
 if re.search(ROLE+r'|\b(?:4001|4133|pdr)\b|herhangi bir lisans|psikolojik danis',norm(body)):
  try:tables,miss=pdf_tables(b)
  except Exception:miss=1
 if not miss:
  try:
   root.mkdir(exist_ok=True)
   tmp=path.with_suffix('.'+str(threading.get_ident()))
   with gzip.open(tmp,'wt',encoding='utf8') as f:json.dump([body,tables],f,ensure_ascii=False)
   tmp.replace(path)
  except OSError:pass
 return body,miss,tables

def ytb_attachment(parent,v):
 p=urlparse(v)
 return (ok(parent) and source_domain(parent)=='ytb.gov.tr' and p.scheme=='https'
         and p.netloc=='dkp.blob.core.windows.net'
         and re.fullmatch(r'/kurumsal-multimedia/[^/\\]+[.]pdf',unquote(p.path),re.I) is not None)

def ytb_read(parent,v):
 if not ytb_attachment(parent,v):raise ValueError('Kurum eki doğrulanamadı')
 with requests.get(v,timeout=(9,22),stream=True,allow_redirects=False) as r:
  r.raise_for_status()
  if r.status_code!=200:raise ValueError('Ek adresi değişti')
  buf=bytearray()
  for chunk in r.iter_content(65536):
   buf.extend(chunk)
   if len(buf)>25000000:raise ValueError('Ek çok büyük')
 if not buf.startswith(b'%PDF'):raise ValueError('PDF bekleniyor')
 part,pm,tt=extract_pdf(bytes(buf))
 if not re.search(r'yurtdisi turkler ve akraba.{0,6}topluluklar baskanligi',norm(part[:3500])):
  raise ValueError('Ek kurum adı doğrulanamadı')
 return part,pm,tt

def portal_links(body):
 pattern=r'https://(?:www[.])?kariyerkapisi[.]gov[.]tr/(?:ilanlar/)?(?:uye)?ilandetay[?][^\s<>"\']+'
 links=set()
 for link in re.findall(pattern,body,re.I):
  for k,value in parse_qs(urlparse(link.replace('&amp;','&')).query).items():
   if k.lower()!='i':continue
   for v in value:
    guid=v.rstrip('.,);]').lower()
    if re.fullmatch(r'[a-f0-9]+(?:-[a-f0-9]+)*',guid):links.add('https://kariyerkapisi.gov.tr/IlanDetay?i='+guid)
 return links

@lru_cache(maxsize=48)
def read(u,depth=0):
 if gazette_url(u):return read_gazette(u)
 b=get(u)
 if b.startswith(b'%PDF'):
  return extract_pdf(b)

 if b.startswith(b'PK'):
  body,tables=office(b);return body,0,tables
 a=doc(b)
 if not depth and source_domain(u) in ('siberguvenlik.gov.tr','devtiyatro.gov.tr','tcdd.gov.tr','hmb.gov.tr','hacibayram.edu.tr'):
  preview=doc(b)
  for x in preview.xpath('//script|//style|//header|//footer|//nav|//aside'):x.drop_tree()
  if len(txt(preview))<250:a=render(u)
 if urlparse(u).hostname=='kariyerkapisi.gov.tr' and 'ilandetay' in u.lower():
  a=render(u)
  kariyer_title=' '.join(a.xpath('//title/text()'))
  if not kariyer_title.strip() or norm(kariyer_title)=='kariyer kapisi' or len(txt(a.xpath('//body')[0] if a.xpath('//body') else a))<250:
   raise ValueError('RSS ilanı bulundu; Kariyer Kapısı ayrıntısı yüklenmedi')
 bases=a.xpath('//base/@href')
 base=urljoin(u,bases[0]) if bases else u
 if not ok(base) or source_domain(base)!=source_domain(u):base=u
 for n in a.xpath('//script|//style|//header|//footer|//nav|//aside'):n.drop_tree()
 main=a.xpath('//*[@id="div_print"]') if source_domain(u)=='saglik.gov.tr' else []
 if not main:main=a.xpath('//article|//main|//*[@id="content"]')
 body=max(main,key=lambda n:len(txt(n))) if main else a
 # Boundaries are preserved for headings and criteria.
 lines=body.xpath('.//h1|.//h2|.//h3|.//h4|.//h5|.//p[not(ancestor::tr)]|.//li[not(.//p)]|.//tr|.//div[not(.//div or .//p or .//li or .//tr)]')
 s='\n'.join(txt(n) for n in lines) if lines else txt(body)
 if len(s)<150 or ('basvuru' in norm(txt(body)) and 'basvuru' not in norm(s)):s=txt(body)
 # Preserve public application links that are rendered as 'click here'.
 for href in body.xpath('.//a/@href'):
  v=urljoin(base,href)
  if ok(v) and urlparse(v).hostname in ('kariyerkapisi.gov.tr','www.kariyerkapisi.gov.tr','www.turkiye.gov.tr','turkiye.gov.tr','isealimkariyerkapisi.cbiko.gov.tr'):
   s+='\nBaşvuru bağlantısı: '+v
 tables=html_tables(body);miss=0;seen=set()
 if not depth:
  for el in body.xpath('.//a[@href]|.//iframe[@src]|.//embed[@src]|.//object[@data]'):
   link=el.get('href') or el.get('src') or el.get('data')
   if not link:continue
   label=txt(el) or el.get('title') or ''
   v=urldefrag(urljoin(base,'/'+link if link.startswith('uploads/') and source_domain(u)=='sivas.edu.tr' else link))[0]
   if re.search(r'yonetmelik|mevzuat|kvkk|aydinlatma|kilavuz|yönerge|iletişim|akademik.takvim',unquote(v),re.I):continue
   # Skip old appointment/result attachments only, never corrections or a call.
   attachment=key(label+' '+unquote(urlparse(v).path.rsplit('/',1)[-1]))
   if re.search(r'sozlesme yapmaya hak kazanan|yedek aday listesi|nihai sonuc listesi',attachment) and not change_title(attachment):continue
   if ytb_attachment(u,v):
    if v in seen:continue
    if len(seen)>=12:miss+=1;break
    seen.add(v)
    try:
     part,pm,tt=ytb_read(u,v);s+='\n'+part;tables.extend(tt);miss+=pm
    except Exception as e:miss+=1;print('Kurum eki okunamadı:',reason(e),flush=True)
    continue
   if source_domain(v) not in (source_domain(u),'resmigazete.gov.tr') and not nameable_attachment(v):continue
   if not (re.search(r'\.(?:pdf|docx|xlsx)(?:-\d+)?(?:$|[?#])',v,re.I) or re.search(r'/(?:download|dosyaindir|indir)/',v,re.I) or labelled_attachment(v,label,u)) or not ok(v) or v in seen:continue
   if len(seen)>=12:miss+=1;break
   seen.add(v)
   try:part,partial,tt=read(v,1);s+='\n'+part;tables.extend(tt);miss+=partial
   except Exception as e:miss+=1;print('Ek okunamadı:',v,str(e)[:140],flush=True)
 if len(s)<100 and not depth and source_domain(u)=='saglik.gov.tr':
  for link in a.xpath('//a[@href]'):
   v=urljoin(u,link.get('href'))
   if ok(v) and v not in seen and source_domain(v)=='saglik.gov.tr' and '.pdf' in v.lower() and re.search('alim|sinav|ilan',norm(txt(link))):
    part,pm,tt=read(v,1);s+='\n'+part;tables.extend(tt);miss+=pm;break
 if 'doesn’t work properly without javascript' in s.lower() or 'doesn\'t work properly without javascript' in s.lower() or len(s)<100 or 'aradiginiz sayfa bulunamadi' in norm(s):raise ValueError('İlan metni okunamadı')
 return s,miss,tables
def labelled_attachment(v,label,parent):
 # Official file endpoints sometimes omit an extension. Require both a
 # download-like address and a document label; never follow normal navigation.
 if not ok(v) or source_domain(v)!=source_domain(parent):return False
 n=norm(label)
 if not re.search(r'\b(?:ek(?:[- ]?\d+)?|ilan metni|nitelik tablosu|kadro tablosu|pozisyon tablosu|basvuru kilavuzu|dosyayi indir|pdf)\b',n):return False
 return bool(re.search(r'/(?:download|dosyaindir|indir|dosya|file|files|ek|eklenti|attachment|belge)(?:/|$)|[?&](?:download|file|dosya|attachment)=',v,re.I))

def nameable_attachment(v):
 return bool(re.search(r'personel|ilan|kadro|pozisyon|nitelik|basvuru',norm(unquote(v))))
def range_sbb(t):
 # The list may include yearless day/month values; they are hints only.
 ds=[]
 for day,mo in re.findall(r'(\d{1,2}) +([a-z]+)',norm(t)):
  if mo in MONTHS:
   n=MONTHS.index(mo)+1;y=now.year+int(n<now.month-6)-int(n>now.month+6)
   ds.append(date(f'{day}.{n}.{y}'))
 return ds[-2:] if len(ds)>=2 else ['','']
REGULATION=r'/mevzuat(?:/|$)|/yonetmelik(?:/|$)|/atama-islemleri(?:/|$)|/kanunlar(?:/|$)|/genelgeler(?:/|$)|/y[oö]nergeler(?:/|$)|/formlar(?:/|$)'
VACANCY=r'(?:personel|memur|isci|danisman|katip|katib|isletmen|gorevli|uzman|mufettis|kontrolor).{0,75}(?:alim|alimi|istihdam|giris sinav|yarisma sinav)|(?:alim|istihdam).{0,50}(?:ilan|duyuru)|(?:alimi yapilacak|personel alinacak|personel alinacaktir|memur alinacaktir)'
CHANGE=r'(?:ilan|alim|basvuru).{0,65}(?:iptal(?:i| edilmistir| edilmesi| edildi)|duzeltme|sure uzatim|uzatilmistir)|(?:iptal|duzeltme).{0,60}(?:ilan|alim)'
def regulation_url(u):
 return bool(re.search(REGULATION,norm(urlparse(u).path)))
def recruitment_title(t):
 n=norm(t)
 return bool(re.search(VACANCY+r'|(?:psikolog|avukat|mutercim|teknisyen[i]?|tekniker[i]?|psikolojik danisman|rehber ogretmen|egitici|egitmen|pdr uzmani|buro personeli|bilgisayar isletmeni|vhki|zabit kati[bp]i) (?:alim[i]?|alinacak|alinacaktir|araniyor|ilan[i]?|istihdami)|personeli alinacag|personel alinacag|basvuruya acil|personel alimi|personel temin|memur alinacag',n) and not re.search(NONJOB+r'|sikca sorulan sorular|eski donem sinav sorulari|sozlesme yapmaya hak|yedek (?:liste|sira)|yedeklerden|hak kazanan|kura cekimi|basvuru sonuclari|yerlestirme sonucu',n))
def change_title(t):
 return bool(re.search(CHANGE,norm(t)))
def generic_links(a,u):
 for l in a.xpath('//a[@href]'):
  title=txt(l) or l.get('title') or l.get('aria-label') or '';v=urldefrag(urljoin(u,l.get('href')))[0]
  if not ok(v) or v==urldefrag(u)[0] or regulation_url(v):continue
  # A card can expose only "Detay", or an image, while the public detail URL
  # contains its actual headline. Never follow an arbitrary category or guess a URL.
  if not (recruitment_title(title) or change_title(title)) and not re.search(NONJOB,norm(title)) and source_domain(v)==source_domain(u):
   slug=key(unquote(urlparse(v).path).rstrip('/').rsplit('/',1)[-1])
   if re.search(r'(?:duyuru(?:lar)?|duyuru-detay|ilan(?:lar)?|haber(?:ler)?|announcement(?:detail)?)/',norm(urlparse(v).path)) and (recruitment_title(slug) or change_title(slug)):
    title=slug
   elif re.fullmatch(r'(?:detay(?:lar)?|devamini oku|incele|tiklayiniz|daha fazla|oku)?',norm(title)):
    parent=l.xpath('ancestor::article[1]|ancestor::li[1]')
    if parent:
     headings=parent[0].xpath('.//h2|.//h3|.//h4')
     if len(headings)==1:
      candidate=txt(headings[0])
      if recruitment_title(candidate) or change_title(candidate):title=candidate
  if len(title)<10 or not (recruitment_title(title) or change_title(title)):continue
  pub=publication(title)
  if pub and pub<recent:continue
  yield title,v,'','',''

def visible_announcement_list(a,u):
 # A genuine list with no relevant announcement is different from a broken
 # or inaccessible directory. Require several individual notice links.
 entries=set()
 for l in a.xpath('//a[@href]'):
  v=urldefrag(urljoin(u,l.get('href')))[0]
  if not ok(v) or source_domain(v)!=source_domain(u) or v==urldefrag(u)[0]:continue
  path=norm(unquote(urlparse(v).path))
  if len(txt(l))<18:continue
  # Some official announcement lists use id-based detail links.
  if re.search(r'/(?:duyurudetay|ilandetay|duyuru|ilan|duyuru-detay)(?:[.]aspx|[.]php)?$',path) and re.search(r'(?:^|&)(?:id|q|duyuruid|ilanid)=\d+(?:&|$)',urlparse(v).query,re.I):
   entries.add(v)
  if source_domain(u)=='osym.gov.tr' and re.search(r'/tr-\d+/[^/]+[.]html$',path) and re.search(r'20\d{2}',txt(l)):
   entries.add(v)
  if re.search(r'/(?:duyuru(?:lar)?|duyuru-detay|ilan(?:lar)?|haber(?:ler)?|announcement(?:detail)?|news-detail|duyurudetay|duyuru_detay)/[^/]+',path) and not re.search(r'/(?:kategori|category|arsiv|archive|sayfa)(?:/|$)',path):
   entries.add(v)
 return len(entries)>=3

KARIYER_RSS='https://kariyerkapisi.gov.tr/RSS'
def kariyer_rss(raw,errors):
 root=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
 if root.tag!='rss' or root.find('channel') is None:raise ValueError('Kariyer Kapısı RSS biçimi doğrulanamadı')
 items=root.findall('./channel/item')
 if not items:raise ValueError('Kariyer Kapısı RSS boş; kapsam doğrulanamadı')
 seen=set()
 for item in items:
  title=(item.findtext('title') or '').strip()
  category=norm(item.findtext('category') or '')
  if re.search(r'merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu',norm(title)+' '+category):continue
  url=(item.findtext('link') or '').strip()
  p=urlparse(url)
  if not title or p.scheme!='https' or p.hostname!='kariyerkapisi.gov.tr' or p.path.lower()!='/ilandetay' or not parse_qs(p.query).get('i'):
   errors.append('Geçersiz RSS ilan kaydı');continue
  if url in seen:continue
  seen.add(url)
  # pubDate is publication metadata, never an application date.
  yield title,url,'','',''
def links(name,u,errors):
 # A blocked HTTP request is reported; no attempt to evade server access controls.
 if name=='Kariyer Kapısı':
  yield from kariyer_rss(get(KARIYER_RSS),errors)
  return
 if name.startswith('İŞKUR'):
  rows,_,_,_,issues=iskur_index.collect(u,get,norm,date,today,reason)
  errors.extend(issues);yield from rows;return
 raw=get(u);a=doc(raw)
 if name=='Eskişehir BB RSS':
  root=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True))
  for item in root.findall('./channel/item'):
   t=item.findtext('title') or '';v=urljoin(u,item.findtext('link') or '')
   if ok(v) and source_domain(v)==source_domain(u) and (recruitment_title(t) or change_title(t)):yield t,v,'','',''
  if not root.findall('./channel/item'):errors.append('RSS içeriği okunamadı')
  return
 if name=='SBB':
  listing=a.xpath('//*[@id="nav2"]//a[@href]')
  if not listing:raise ValueError('SBB liste yapısı bulunamadı')
  for l in listing:
   title=txt(l);start,end=range_sbb(title)
   if (candidate_title(title) or recruitment_title(title)) and not re.search(r'merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu',norm(title)):yield title,urljoin(u,l.get('href')),'',start,end
 elif name.startswith('Resmî Gazete'):
  # The official index links to separate documents with institution names only.
  rows=a.xpath('//a[contains(translate(@href,"PDF","pdf"),".pdf")]')
  if not rows and 'cesitli ilanlar' not in norm(txt(a)):raise ValueError('Çeşitli ilanlar dizini doğrulanamadı')
  for l in rows:
   title=txt(l)
   if title and not re.search(r'merkez bankasi|doviz kurlari',norm(title)):
    yield title,urljoin(u,l.get('href')),'','',''
 else:
  candidates=list(generic_links(a,u))
  if not candidates and ('{{' in txt(a) or name in ('Antalya BB','Hazine ve Maliye Bakanlığı','Devlet Tiyatroları Genel Müdürlüğü','Siber Güvenlik Başkanlığı','Türkiye Cumhuriyeti Devlet Demiryolları','MSB Personel Temin','Kıyı Emniyeti Genel Müdürlüğü')):
   try:
    a=render(u);candidates=list(generic_links(a,u))
   except Exception:errors.append('Dinamik liste yüklenemedi')
  if name=='Ankara BB':
   pages=list(dict.fromkeys(urljoin(u,x) for x in a.xpath('//a/@href') if re.fullmatch(r'/duyurular[?]page=[23]',x)))
   for page in pages:
    try:candidates.extend(generic_links(doc(get(page)),page))
    except Exception as e:errors.append(reason(e))
  recognized=visible_announcement_list(a,u) or (name=='Trabzon Üniversitesi' and len(a.xpath('//a[starts-with(@href,"/Duyuru/")]'))>=3 or name=='Siber Güvenlik Başkanlığı' and len(a.xpath('//a[starts-with(@href,"/haberler/")]'))>=3 or name=='Devlet Tiyatroları Genel Müdürlüğü' and len(a.xpath('//a[starts-with(@href,"/duyurular/")]'))>=3 or name=='Ankara BB' and len(a.xpath('//a[starts-with(@href,"/duyurular/")]'))>=3 or name=='Eskişehir BB' and len(a.xpath('//a[contains(@href,"icerik-detay.php")]'))>=3 or name=='Antalya BB' and len(a.xpath('//a[contains(@href,"/tr/duyuru-detay/")]'))>=3)

  # Follow actual institution navigation to a bounded number of announcement pages.
  # Do not infer an institution from the exam/address city or crawl arbitrary domains.
  local_host=urlparse(u).hostname or ''
  def domain(h):
   return '.'.join((h or '').split('.')[-3:]) if (h or '').endswith(('.gov.tr','.edu.tr','.bel.tr','.org.tr')) else h
  nav=[]
  for l in a.xpath('//a[@href]'):
   label=norm(txt(l));v=urljoin(u,l.get('href'))
   if re.fullmatch(r'(?:tum |guncel )?(?:duyurular(?:i)?|duyuru|ilanlar(?:i)?|ilan|personel alim(?:i| ilanlari)|personel daire baskanligi|insan kaynaklari(?: ve egitim dairesi)?|kariyer|is ilanlari)(?: gor| goruntule| listele| icin tiklayiniz)?',label) and ok(v) and domain(urlparse(v).hostname)==domain(local_host) and not regulation_url(v) and urldefrag(v)[0]!=urldefrag(u)[0] and v not in nav:
    nav.append(v)
  if not candidates or not recognized or urlparse(u).path.rstrip('/').lower() in ('','/home','/default.aspx'):
   for v in nav[:3]:
    try:
     sub=doc(get(v));candidates.extend(generic_links(sub,v));recognized=recognized or visible_announcement_list(sub,v)
    except Exception as e:errors.append(reason(e))
  candidates=list(dict.fromkeys(candidates))
  if not candidates and not recognized and not errors:errors.append('Duyuru listesi doğrulanamadı')
  candidates.sort(key=lambda x:publication(x[0]) or '',reverse=True)
  yield from candidates

def source_domain(u):
 h=urlparse(u).hostname or ''
 return '.'.join(h.split('.')[-3:])
def key(s):
 return re.sub(r'[^a-z0-9]+',' ',norm(s)).strip()
def issuer(title,sources,aliases):
 prefix=key(title.split(' - ',1)[0])
 choices=[]
 for name in sources:
  if name in ('Kariyer Kapısı','SBB','ÖSYM') or name.startswith(('İŞKUR','Resmî Gazete')):continue
  for alias in [name]+aliases.get(name,[]):
   k=key(alias)
   if k and (prefix==k or prefix.startswith(k+' ')):
    choices.append((len(k),name))
 return max(choices)[1] if choices else ''
def signature(title,name):
 n=key(title);k=key(name)
 n=n.replace(k,' ') if k else n
 # Keep distinctive numbers, date and job terminology. Generic filler is not evidence.
 return set(n.split())-set('tc rektorlugu rektorlugu rektorlugunden baskanligi genel mudurlugu ilani ilan duyurusu duyuru alimi alim tarihli adet yili yil b 4 sozlesmeli personel'.split())
def title_match(feed,title,name):
 if not recruitment_title(title) or change_title(title):return False
 f=signature(feed,name);t=signature(title,name)
 # Refuse ambiguous generic notices; exact public backlink or verified seed is needed.
 if not f:return False
 if any(x.isdigit() and x not in t for x in f):return False
 return len(f&t)/len(f)>=0.75 and len(f&t)/max(1,len(t))>=0.55
def correction_related(original,change,name):
 old=re.search(D,norm(original));notice=re.search(D,norm(change))
 if old and notice and date(old[0]) and date(notice[0]) and date(notice[0])<date(old[0]):return False
 a=signature(original,name);b=signature(change,name)-set('iptal iptali edilmistir edildi edilmesi duzeltme uzatilmistir sure uzatim'.split())
 if a and b:return bool(a&b)
 return bool(re.search(r'sozlesmeli personel|memur|isci',norm(original)) and re.search(r'sozlesmeli personel|memur|isci',norm(change)))
def deduplicate(rows,sources,aliases):
 out={};keys={}
 for row in rows:
  n=issuer(row['title'],sources,aliases) or (row['source'] if row['source'] in sources and not row['source'].startswith(('İŞKUR','Resmî Gazete')) and row['source'] not in ('SBB','ÖSYM') else '')
  sig=(n,row.get('city',''),row.get('district',''),norm(row['role']),norm(row.get('positionCode','')),row['start'],row['end'],norm(row['excerpt']))
  if not n or sig not in keys:
   out[row['id']]=row
   if n:keys[sig]=row['id']
   continue
  old=out[keys[sig]]
  # Prefer an institutional page over its independent official-gazette duplicate.
  if (not row.get('recheckReason'),bool(row.get('kariyer')),not row['source'].startswith('Resmî Gazete'))>(not old.get('recheckReason'),bool(old.get('kariyer')),not old['source'].startswith('Resmî Gazete')):
   out.pop(old['id']);out[row['id']]=row;keys[sig]=row['id']
 return list(out.values())
def register_rss_sources(sources,feed,previous,registry,fallback=False):
 # Only curated official domains, and only issuers in today's feed or still
 # active from the previous snapshot. No guessed domain or broad crawl.
 catalog={**sources,**{n:u for n,u in registry.get('institutions',{}).items() if n not in sources and ok(u)}}
 needed={issuer(t,catalog,registry.get('aliases',{})) for t,*_ in feed}
 needed.update(r['source'] for r in previous)
 if fallback:needed.update(registry.get('institutions',{}))
 return {**sources,**{n:catalog[n] for n in sorted(needed) if n in catalog and n not in sources}}

def rss_plan(feed,sources,found,registry):
 plans={}; extra={}
 for title,url,*_ in feed:
  guid=parse_qs(urlparse(url).query).get('i',[''])[0]
  name=issuer(title,sources,registry.get('aliases',{}))
  # Explicit, manually corroborated public links are tied to this GUID only.
  seed=registry.get('seeds',{}).get(guid)
  if not name:
   plans[url]=('',[],'unmapped');continue
  # The ministry and its subdepartments can publish on different subdomains
  # of the same registered official domain. Read these only for that issuer.
  own=[x for items in found.values() for x in items if ok(x[1]) and source_domain(x[1])==source_domain(sources[name])]
  matched=list(dict.fromkeys(x[1] for x in own if title_match(title,x[0],name)))
  if seed and name==seed[0] and ok(seed[1]) and source_domain(seed[1])==source_domain(sources[name]):
   v=seed[1];extra[v]=(title,v,'','','',name)
   copies=[c for c in registry.get('copies',{}).get(guid,[])[:2] if ok(c) and source_domain(c)==source_domain(v) and c!=v]
   for c in copies:extra[c]=(title,c,'','','',name)
   plans[url]=(name,list(dict.fromkeys([v]+copies+matched)),'seed');continue
  if len(matched)==1:
   v=matched[0];extra[v]=(title,v,'','','',name)
  # A generic title is not proof. A unique distinctive title or an exact
  # portal backlink will be checked against the official document below.
  plans[url]=(name,matched,'title' if len(matched)==1 else 'ambiguous')
 return plans,extra
def gazette_url(u):
 return ok(u) and source_domain(u)=='resmigazete.gov.tr' and bool(re.fullmatch(r'/ilanlar/eskiilanlar/20\d{2}/\d{2}/20\d{6}-4-\d+[.]pdf',urlparse(u).path))

def add_gazette_items(items,plans,registry,status,sources):
 for rss,(name,urls,method) in plans.items():
  guid=parse_qs(urlparse(rss).query).get('i',[''])[0]
  route=registry.get('gazette',{}).get(guid)
  if not route or route[0]!=name or not gazette_url(route[1]):continue
  v=route[1]
  if identity(v) in items:continue
  label='Resmî Gazete ek belgeler'
  sources.setdefault(label,v)
  st=status.setdefault(label,dict(url=v,count=0,error='',miss=0))
  st['count']+=1
  items[identity(v)]=(name+' - Personel alım ilanı',v,'','','',label)

def gazette_head_match(title,head,name):
 words=signature(title.split(' - ',1)[-1],name)-set('hakkinda ilanlari duzeyinde duyurusu duyuru rektorlugunden adedi adet ile icin ve sinav giris yarisma personeli'.split())
 keywords={w for w in words if w.isalpha() and len(w)>3}
 numbers={w for w in words if w.isdigit()}
 return len(keywords)>=2 and keywords.issubset(set(head.split())) and numbers.issubset(set(head.split())) and bool(re.search(r'buro|danisman|uzman|mufettis|bilisim|muhendis|memur|isci|katip|restorator|isletmeni', ' '.join(keywords)))

def gazette_choice(name,rss,title,registry,metadata,excluded,require_complete=True):
 guid=parse_qs(urlparse(rss).query).get('i',[''])[0]
 route=registry.get('gazette',{}).get(guid)
 canonical=next(iter(portal_links(rss)),rss)
 choices=[]
 for v,(n,m) in metadata.items():
  if not n.startswith('Resmî Gazete') or not gazette_url(v) or v in excluded:continue
  if m.get('notjob') or m.get('conflict') or (require_complete and not source_document_complete(m)):continue
  if m.get('links') and canonical not in m['links']:continue
  head=m.get('issuerHead','')
  # Exact curated document requires an issuer substring AND the actual role
  # heading. A new document can be matched only by an explicit portal GUID
  # plus issuer, or a distinctive unique headline and issuer.
  mapped=route and route[0]==name and route[1]==v and all(key(k) in m.get('headline','') for k in route[2:]) and key(route[2]) in head
  named=bool(key(name) and key(name) in head)
  if mapped or (named and (canonical in m.get('links',set()) or gazette_head_match(title,head,name))):
   choices.append(v)
 return choices

def source_document_complete(m):
 return bool(m and not m.get('notjob') and not m.get('conflict') and m.get('dates') and m.get('criteria') and not m.get('missing'))

def cross_source_conflict(rss,name,urls,registry,metadata,excluded):
 guid=parse_qs(urlparse(rss).query).get('i',[''])[0]
 route=registry.get('gazette',{}).get(guid)
 if not route or route[0]!=name or not gazette_url(route[1]):return set()
 group=set(urls[:1]+[v for v in urls if v in registry.get('copies',{}).get(guid,[])]+[route[1]])
 canonical=next(iter(portal_links(rss)),rss)
 metas=[metadata[v][1] for v in group if v in metadata]
 periods={(m['start'],m['end']) for m in metas if m.get('dates')}
 clocks={m['clock'] for m in metas if m.get('dates') and m.get('clock')}
 if group&excluded or any(m.get('conflict') or (m.get('links') and canonical not in m['links']) for m in metas) or len(periods)>1 or len(clocks)>1:return group
 return set()

def start_clock(body,a):
 if not a:return ''
 # Require explicit opening wording near the date; do not reuse a closing/exam clock.
 for m in re.finditer(r'(?:basvurular(?:i)?|basvuru baslangic(?: tarihi)?|basvuru baslayis(?: tarihi)?)\s*[: ]*('+r'\d{1,2}[./-]\d{1,2}[./-]20\d{2}'+r')\s*(?:tarihinde|tarihinden)?\s*(?:saat\s*)?([0-2]?\d[:.]\d{2})',norm(body)):
  if date(m[1])==a:return m[2].replace('.',':').zfill(5)
 return ''
def active_window(a,b,clock,conflict,at,opening=''):
 if conflict or not a or not b or a>b:return 'unknown'
 d=at.date().isoformat()
 if a>d or (a==d and opening and opening>at.strftime('%H:%M:%S')):return 'upcoming'
 if b<d or (b==d and clock and clock<=at.strftime('%H:%M:%S')):return 'expired'
 if b==d and not clock:return 'unknown'
 return 'active'
def later_today(a,b,clock,conflict,at,opening):
 if not opening or a!=at.date().isoformat() or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?',opening):return False
 start=datetime.fromisoformat(a+'T'+opening).replace(tzinfo=at.tzinfo)
 return start>at and active_window(a,b,clock,conflict,start,opening)=='active'

def last_day_unknown(a,b,clock,conflict,at):
 # The date is known, but on the final day the closing hour is not.
 # Preserve the candidate for manual confirmation; never count it as open.
 return bool(not conflict and a and b and not clock and a<=b==at.date().isoformat())

def identity(u):return hashlib.sha256(urldefrag(u)[0].encode()).hexdigest()[:18]
PROVINCES=json.loads(Path('provinces.json').read_text())
TARGET_CITIES=('Ankara','Antalya','Eskişehir')
DISTRICTS={
 'Ankara':'Akyurt Altındağ Ayaş Bala Beypazarı Çamlıdere Çankaya Çubuk Elmadağ Etimesgut Evren Gölbaşı Güdül Haymana Kahramankazan Kalecik Keçiören Kızılcahamam Mamak Nallıhan Polatlı Pursaklar Sincan Şereflikoçhisar Yenimahalle'.split(),
 'Antalya':'Akseki Aksu Alanya Demre Döşemealtı Elmalı Finike Gazipaşa Gündoğmuş İbradı Kaş Kemer Kepez Konyaaltı Korkuteli Kumluca Manavgat Muratpaşa Serik'.split(),
 'Eskişehir':'Alpu Beylikova Çifteler Günyüzü Han İnönü Mahmudiye Mihalgazi Mihalıççık Odunpazarı Sarıcakaya Seyitgazi Sivrihisar Tepebaşı'.split()
}
# District names that repeat outside the focus provinces need a province or explicit local source.
AMBIGUOUS_DISTRICTS={'aksu','kemer','golbasi','inonu','han','evren','tepebasi'}
# Match only explicitly labelled workplaces. Neither an exam venue, the
# application address nor the city where an issuer is based is a workplace.
WORKPLACE=re.compile(r'(?im)(?:^|[^\w])(?:görev yeri|görev yapılacak yer|çalışma yeri|çalışma adresi|istihdam yeri|görev yapılacak il|istihdam edileceği il|görev ili|görev yapacağı (?:il|yer)|atanacağı il|çalışılacak (?:il|yer)|görevlendirileceği (?:il|yer))\s*[:\-–]\s*([^\n;|]+)')
def workplace(body):
 return ' / '.join(WORKPLACE.findall(body))

def target_place(body,location='',sourcecity='',name=''):
 loc=location or workplace(body)
 if not loc:return '',''
 city,district=job_location('',loc)
 n=norm(loc)
 if city:
  if city in DISTRICTS:
   ds=[d for d in DISTRICTS[city] if re.search(r'(?<![a-z])'+re.escape(norm(d))+r'(?![a-z])',n)]
   if len(ds)==1:district=ds[0]
  return city,district
 if any(re.search(r'(?<![a-z])'+re.escape(norm(p))+r'(?![a-z])',n) for p in PROVINCES):return '',''
 matches=[(c,d) for c,ds in DISTRICTS.items() for d in ds if re.search(r'(?<![a-z])'+re.escape(norm(d))+r'(?![a-z])',n) and (norm(d) not in AMBIGUOUS_DISTRICTS or sourcecity==c)]
 return matches[0] if len(matches)==1 else ('','')

def job_location(body,location=''):
 # Only actual workplace fields; office address, exam venue and issuer are not evidence.
 location=location or workplace(body)
 if not location:return '',''
 n=norm(location)
 matches=[p for p in PROVINCES if re.search(r'(?<![a-z])'+re.escape(norm(p))+r'(?![a-z])',n)]
 if len(matches)!=1:return '',''
 city=matches[0];district=''
 m=re.match(r'^([a-z ]{1,32})\s*[/\-]\s*([a-z ]{1,32})$',n)
 if m:
  other=m[2].strip() if m[1].strip()==norm(city) else m[1].strip() if m[2].strip()==norm(city) else ''
  district=other.title()
 return city,district

@lru_cache(maxsize=1)
def attachment_routes():
 try:return json.loads(Path('rss_routes.json').read_text()).get('attachments',{})
 except (OSError,ValueError):return {}

def iskur_clock(title,end):
 # Directory rows include a trailing date and clock. Midnight is a next-day
 # sentinel. It cannot establish the application closing time.
 m=re.search(r' · (\d{1,2}[./-]\d{1,2}[./-]20\d\d)\s+((?:[01]\d|2[0-3]):[0-5]\d)(?::00)?\s*$',title)
 return m[2] if m and m[2]!='00:00' and date(m[1])==end else ''

def inspect(item):
 title,url,sourcecity,start,end,name=item
 try:
  body,miss,tables=read(url);tables=list(tables)
 except Exception as e:
  print('Belge okunamadı:',url,str(e)[:160],flush=True)
  return [],False,0,{'error':reason(e)}
 results=[]
 extra_docs=attachment_routes().get(url,[])
 for v in extra_docs:
  try:
   part,pm,tt=read(v,1)
   if key(name) not in key(part[:1500]):raise ValueError('Ek belge kurum adı doğrulanamadı')
   body+='\n'+part;tables.extend(tt);miss+=pm
  except Exception as e:
   miss+=1;print('Resmî ilan eki okunamadı:',v,str(e)[:120],flush=True)
 da,db,dc,df,opening=period(body)
 listed_clock=iskur_clock(title,end) if name.startswith('İŞKUR') and db and db==end else ''
 document_clock=dc
 if listed_clock and not dc:dc=listed_clock
 if re.search(r'(?:ilan(?:i|imiz)?|alim(?:i)?|basvurular) (?:iptal edilmis|iptal edildi|durduruldu|sona ermis|sona erdi)',norm(body[:4500])):df=True
 if end and db and db!=end:df=True
 if start and da and da!=start:df=True
 opening=opening or start_clock(body,da)
 meta=dict(start=da,end=db,clock=dc,opening=opening,title=title,conflict=df,missing=miss)
 meta.update({'unverified_candidates':0,'window':active_window(da,db,dc,df,now,opening or start_clock(body,da)),'dates':bool(da and db and not df),'criteria':bool(re.search(r'mezun|aranan nitelikler|aranan sartlar|ozel sartlar|ogrenim durumu',norm(body)) and re.search(r'kpss|basvuru sart|pozisyon|kadro',norm(body))),'links':portal_links(body)})
 if central_notice(title,body) or regulation_url(url) or change_title(title) or re.search(NONJOB,norm(title)) or not (recruitment_title(title) or re.search(VACANCY,norm(body[:3500])) or (name.startswith('İŞKUR') and re.search(r'meslek adi|meslek unvani|acik is sayisi|personel alim|is basvuru',norm(body)))):
  return [],True,miss,dict(meta,window='unknown',dates=False,notjob=True)
 meta['psychOnly']=bool(re.search(r'psikoloji lisans programindan mezun',norm(body)) and not re.search(r'psikolojik danismanlik|buro personeli|herhangi bir lisans|destek personeli',norm(body)))
 meta['city'],meta['district']=job_location(body)
 meta['sourceCity']=sourcecity
 meta['headline']=key(body[:1850])
 meta['issuerHead']=key(body[:350])
 meta['relativePeriod']=bool(re.search(r'(?:ilan(?:in)?|duyuru(?:nun|sunun)?).{0,70}(?:yayimlandigi|yayinlandigi|yayimlanmasini|yayinlanmasini).{0,100}(?:itibaren|takip eden).{0,90}(?:gun|is gunu)',norm(body)))
 meta['roles']=sorted(set(re.findall(r'\b(?:buro personeli|psikolog|psikolojik danisman|memur|buro gorevlisi|veri hazirlama ve kontrol isletmeni|teknisyen|hemsire|muhendis|tekniker|destek personeli|guvenlik gorevlisi|zabit katibi|bilgisayar isletmeni)\b',norm(body))))
 all_candidates=candidates(title,body,tables,exam_year=None,generalized=True)
 for result,code,quota,location,criteria in all_candidates:
  a,b,clock,conflict=dates(criteria)
  if not a and not b and not conflict:a,b,clock,conflict=da,db,dc,df
  elif not conflict:
   a=a or da;b=b or db;clock=clock or dc;conflict=df or bool(da and a!=da or db and b!=db)
  conflict=conflict or df or bool(da and da!=a or db and db!=b)
  rs=a;re_=b
  if b and end and b!=end:conflict=True
  if a and start and a!=start:conflict=True
  clock_mismatch=bool(listed_clock and b==end and any(t and t[:5]!=listed_clock for t in (document_clock,clock)))
  if listed_clock and b==end:
   if clock_mismatch:clock=min(t for t in (clock,document_clock,listed_clock) if t)
   else:clock=clock or listed_clock
  at=now
  if today!=at.date().isoformat():at=datetime.fromisoformat(today+'T'+at.strftime('%H:%M')).replace(tzinfo=at.tzinfo)
  opening=meta["opening"] or start_clock(body,a)
  window=active_window(a,b,clock,conflict,at,opening)
  if window!='active' and not later_today(a,b,clock,conflict,at,opening) and not last_day_unknown(a,b,clock,conflict,at):
   meta['unverified_candidates']+=int(window=='unknown');continue
  if clock_mismatch:
   result.update(recheckReason='İŞKUR listesi ve belgede kapanış saatleri farklı',lastVerified=today)
  elif listed_clock and not document_clock and clock==listed_clock:result['clockSource']='İŞKUR il listesi'
  if miss:
   result['checks'].append('Bazı ilan ekleri okunamadı')
   result.update(recheckReason='İlanın bazı ekleri veya tabloları okunamadı',lastVerified=today)
  # Common conditions may apply to all rows; never assume they are fulfilled.
  result['notice']='Genel şartlar ve varsa düzeltme ilanını kontrol et.'
  city,district=target_place(criteria,location,sourcecity,name)
  if not city and not location and not workplace(criteria) and (len(all_candidates)==1 or (not tables and not name.startswith('İŞKUR') and len(WORKPLACE.findall(body))==1)):
   city,district=target_place(body,sourcecity=sourcecity,name=name)
  if not city:
   meta['unverified_candidates']+=1
   meta['placeUnknown']=meta.get('placeUnknown',0)+1
   result['checks'].append('Görev yeri doğrulanmalı')
  if name=='İŞKUR işçi':result['status']='İşçi / şirket'
  apply=''
  for m in re.finditer(r'https?://[^\s<>()"\']+',body):
   v=m[0].rstrip('.,;')
   if ok(v) and urlparse(v).hostname in ('kariyerkapisi.gov.tr','turkiye.gov.tr','www.turkiye.gov.tr','isealimkariyerkapisi.cbiko.gov.tr'):apply=v;break
  anchor=(norm(title)+' '+a+' '+b) if name=='SBB' else url
  uid=identity(anchor+'?position='+norm(code or result['role']+' '+criteria)+'&place='+key(city+' '+district))
  display=title
  if name.startswith('İŞKUR'):
   display=re.sub(r' · \d{1,2}[./-]\d{1,2}[./-]20\d\d\s+\d{2}:\d{2}(?::\d{2})?\s*$','',title)
  result['excerpt']=re.sub(r'\b\d{7,}\b|\S+@\S+','…',result['excerpt'])
  if name=='SBB':result['checks'].append('SBB ilan bağlantısı geçici olabilir. Kurum duyurusunu kontrol et.')
  results.append(dict(result,clock=clock,opening=opening,positionCode=code,title=display[:150]+' · '+result['role']+(' ('+code+')' if code else ''),url=url,city=city,district=district,sourceCity=sourcecity,start=rs,end=re_,source=name,id=uid,quota=quota if quota.isdigit() else '',apply=apply,version=9,verifiedDates=True,seen=today))
 return results,True,miss,meta

def reason(e):
 if isinstance(e,iskur_http.Deferred):return str(e)
 if isinstance(e,requests.exceptions.RetryError):
  code=re.search(r'too many (\d{3})',str(e));return ('HTTP '+code[1]+' (tekrar denendi)') if code else 'Kaynak yanıt vermedi'
 if 'certificate verify' in str(e).lower() or isinstance(e,requests.exceptions.SSLError):return 'Sertifika doğrulanamadı'
 if isinstance(e,requests.exceptions.HTTPError):return 'HTTP '+str(e.response.status_code)
 if isinstance(e,requests.exceptions.Timeout) or 'timed out' in str(e).lower():return 'Zaman aşımı'
 if 'BrowserType.' in str(e) or 'Page.goto' in str(e):return 'Dinamik içerik okunamadı'
 if 'httpsconnectionpool' in str(e).lower() or isinstance(e,(requests.exceptions.ConnectionError,requests.exceptions.ChunkedEncodingError)):return 'Bağlantı kurulamadı'
 return str(e).split('\n')[0][:120] or type(e).__name__
def safe_inspect(item):
 try:return inspect(item)
 except Exception as e:
  print('İşlenemedi',item[1],reason(e),flush=True)
  return [],False,0,{'error':reason(e)}
def discover(pair):
 name,u=pair;errors=[];found=[]
 if name=='Kariyer Kapısı':u=KARIYER_RSS
 if name.startswith('İŞKUR'):
  rows,fresh,stale,states,issues=iskur_index.collect(u,get,norm,date,today,reason)
  return name,dict(url=u,count=len(fresh),error='; '.join(issues),miss=0,cityIndex=states,catalogRecovered=len(stale),_fresh=list(fresh),_stale=list(stale)),rows
 try:
  # Preserve already observed announcements if a later page fails.
  found.extend(links(name,u,errors))
  err='; '.join(errors[:3])+(' (+'+str(len(errors)-3)+')' if len(errors)>3 else '') if errors else ''
  if not found and not err and name in ('SBB','Kariyer Kapısı'):err='Liste boş veya bağlantılar doğrulanamadı'
 except Exception as e:err=reason(e)
 return name,dict(url=u,count=len(found),error=err,miss=0),found

def rss_index_targets(feed,sources,registry):
 targets={}
 for title,url,*_ in feed:
  name=issuer(title,sources,registry.get('aliases',{}))
  guid=parse_qs(urlparse(url).query).get('i',[''])[0]
  seed=registry.get('seeds',{}).get(guid)
  if name and not (seed and seed[0]==name and ok(seed[1]) and source_domain(seed[1])==source_domain(sources[name])):
   targets.setdefault(name,[]).append(title)
 return targets

def discover_rss_indexes(pair,indexes,expected=None):
 name,st,found=discover(pair)
 titles=(expected or {}).get(name,[])
 def covered():
  return all(any(title_match(t,x[0],name) for x in found) for t in titles)
 if found and not st['error'] and covered():return name,st,found
 diagnostics=[]
 for v in indexes.get(name,[])[:3]:
  if not ok(v) or v==pair[1] or source_domain(v)!=source_domain(pair[1]):continue
  _,alt,items=discover((name,v))
  if items:
   found=list(dict.fromkeys(found+items))
   st['count']=len(found)
   st['alternateIndex']=v
   if not alt['error']:st['error']=''
   else:st['error']=alt['error']
   if covered() and not st['error']:break
  else:diagnostics.append(alt['error'] or 'Alternatif liste boş')
 if diagnostics:st['alternateErrors']=diagnostics
 return name,st,found

def rss_transient(result):
 error=result[3].get('error','')
 return not result[1] and transient_error(error)

def transient_error(error):
 return error in ('Zaman aşımı','Bağlantı kurulamadı','Kaynak yanıt vermedi') or bool(re.fullmatch(r'HTTP 50[0234](?: \(tekrar denendi\))?',error))

def retry_discovery(pair,first):
 name,st,found=first
 if name.startswith('İŞKUR') or found or not transient_error(st['error']):return first
 local_state.rss_timeout=(15,40)
 try:_,new,items=discover(pair)
 finally:del local_state.rss_timeout
 st['indexRetried']=1
 if items or not new['error']:
  st.update(new);st['indexRecovered']=int(not new['error']);return name,st,items
 return name,st,found

def rss_retry(item):
 # Retry only an ordinary public request, with a larger bounded timeout.
 local_state.rss_timeout=(15,40)
 try:return safe_inspect(item)
 finally:del local_state.rss_timeout

def safe_inspect_rss(item):
 result=safe_inspect(item)
 if not rss_transient(result):return result
 time.sleep(1)
 return rss_retry(item)

def recover_rss_documents(results,items,extra,skip=(),limit=12):
 selected=[];seen_domains=set()
 for item in items:
  u=item[1];domain=source_domain(u)
  if u in extra and u not in skip and domain not in seen_domains and rss_transient(results[u]):
   selected.append(item);seen_domains.add(domain)
  if len(selected)>=limit:break
 retried=set();recovered=set()
 with ThreadPoolExecutor(3) as pool:
  for item,result in zip(selected,pool.map(rss_retry,selected)):
   u=item[1];retried.add(u);results[u]=result
   if result[1]:recovered.add(u)
 return retried,recovered

def critical_catalog(path):
 if not path.exists():return {}
 raw=path.read_text()
 if not raw.startswith('window.DATA='):raise ValueError('İlan hafızası okunamadı')
 data=json.loads(raw[12:])
 catalog=data.get('criticalCatalog',{})
 return catalog if isinstance(catalog,dict) else {}

def critical_index(name,url):
 return name=='Kariyer Kapısı' and url==KARIYER_RSS or name.startswith('Resmî Gazete ') and bool(re.fullmatch(r'https://www[.]resmigazete[.]gov[.]tr/ilanlar/eskiilanlar/20\d{2}/\d{2}/20\d{6}-4[.]htm',url))

def catalog_links(name,url,st,live,old,new,at):
 # Cache only official index discoveries, not document contents or open status.
 if not critical_index(name,url):return live
 st['liveCount']=len(live)
 st['cachedCount']=0
 if not st['error']:
  new[url]=dict(day=at.date().isoformat(),links=live)
  return live
 prior=old.get(url,{})
 if not isinstance(prior,dict):return live
 try:age=(at.date()-Day.fromisoformat(prior['day'])).days
 except (KeyError,TypeError,ValueError):return live
 if not 0<=age<=(7 if name=='Kariyer Kapısı' else 21):return live
 entries=prior.get('links',[])
 if not isinstance(entries,list):return live
 cached=[]
 for row in entries:
  if not isinstance(row,(list,tuple)) or len(row)!=5 or not all(isinstance(v,str) for v in row):continue
  title,v,*_=row
  if title and (bool(portal_links(v)) and ok(v) and urlparse(v).hostname=='kariyerkapisi.gov.tr' and urlparse(v).path.lower()=='/ilandetay' if name=='Kariyer Kapısı' else gazette_url(v) and urlparse(v).path.startswith(urlparse(url).path[:-4]+'-')):
   cached.append(tuple(row))
 new[url]=dict(day=prior['day'],links=cached)
 # Never use cached entries to work around a denial or an explicit missing page.
 if not transient_error(st['error']):return live
 present={r[1] for r in live}
 recovered=[r for r in cached if r[1] not in present]
 st['cachedCount']=len(recovered)
 if recovered:st['catalogDay']=prior['day']
 return list(live)+recovered

def retry_index_order(discoveries):
 candidates=[i for i,(n,st,links_) in enumerate(discoveries) if not n.startswith('İŞKUR') and not links_ and transient_error(st['error'])]
 gazette=[i for i in candidates if critical_index(discoveries[i][0],discoveries[i][1]['url'])]
 # Reserve two slots for the newest Gazette issues without starving other sources.
 return (gazette[:2]+[i for i in candidates if i not in gazette[:2]])[:8]

def critical_coverage(status):
 rss=status.get('Kariyer Kapısı',{})
 # An RSS document verification error does not imply the index itself failed.
 rss_live=not rss.get('indexError',rss.get('error',''))
 gazette=[st for n,st in status.items() if n.startswith('Resmî Gazete ') and critical_index(n,st.get('url',''))]
 gazette_live=sum(not st['error'] for st in gazette)
 return dict(rssLive=rss_live,gazetteAvailable=gazette_live,gazetteTotal=len(gazette),criticalIncomplete=not rss_live or gazette_live<len(gazette))

def previous_rows(path,at):
 # The published snapshot is committed to main by Actions; it survives runners.
 if not path.exists():return []
 raw=path.read_text()
 if not raw.startswith('window.DATA='):raise ValueError('İlan hafızası okunamadı')
 data=json.loads(raw[12:])
 if data.get('version')!=9:return []
 rows=data.get('rows',[])+data.get('timed',{}).get('rows',[])+data.get('pending',[])
 return [r for r in rows if r.get('verifiedDates') is True and r.get('city') in TARGET_CITIES
         and r.get('kind') in ('PDR','İdari') and ok(r.get('url',''))
         and (active_window(r.get('start'),r.get('end'),r.get('clock'),False,at,r.get('opening',''))=='active'
          or later_today(r.get('start'),r.get('end'),r.get('clock'),False,at,r.get('opening',''))
          or last_day_unknown(r.get('start'),r.get('end'),r.get('clock'),False,at))]
def add_previous_items(items,previous,sources,found):
 for r in previous:
  name=r['source'];url=r['url']
  if name not in sources:continue
  # A missing link is not a reason to forget a previously verified document.
  # Honor an explicit new listing (including a revised/expired end date).
  listed=next((x for x in found.get(name,[]) if x[1]==url),None)
  items.setdefault(identity(url),(*listed,name) if listed else
                   (r['title'].split(' · ',1)[0],url,r.get('sourceCity',''),'','',name))
def keep_unreadable(previous,rows,failures,excluded,at):
 for r in previous:
  url=r['url']
  if url in excluded or url not in failures or failures[url] in ('HTTP 404','HTTP 410') or r['id'] in rows:continue
  if active_window(r['start'],r['end'],r.get('clock'),False,at,r.get('opening',''))!='active' and not later_today(r['start'],r['end'],r.get('clock'),False,at,r.get('opening','')) and not last_day_unknown(r['start'],r['end'],r.get('clock'),False,at):continue
  # Never present an old verification as a new one; a fresh successful read replaces it.
  rows[r['id']]=dict(r,recheckReason=failures[url],lastVerified=r.get('lastVerified') or r['seen'])
def iskur_previous_state(previous,status,fresh):
 # A prior link absent from a confirmed complete city directory is withdrawn.
 # A directory outage is not evidence of expiry or cancellation.
 withdrawn=set();pending=set()
 for r in previous:
  if not r['source'].startswith('İŞKUR') or r['url'] in fresh:continue
  state=status.get(r['source'],{}).get('cityIndex',{}).get(r.get('sourceCity') or r['city'],{}).get('state')
  (withdrawn if state=='ok' else pending).add(r['url'])
 return withdrawn,pending
def main():
 iskur_http.prune()
 for f in (Path(os.environ.get('KAMU_CACHE','.kamu-cache'))/'gazette').glob('*.json'):
  if time.time()-f.stat().st_mtime>30*86400:f.unlink()
 for f in Path(os.environ.get('KAMU_CACHE','.kamu-cache')).glob('*.json.gz'):
  if time.time()-f.stat().st_mtime>30*86400:f.unlink()
 sources=json.loads(Path('sources.json').read_text())
 registry=json.loads(Path('rss_routes.json').read_text())
 path=Path('docs/data.js')
 previous=previous_rows(path,now)
 old_catalog=critical_catalog(path);catalog={};cached_gazette=set()
 # Keep the full recent window each day; also revisit still-valid known URLs.
 for i in range(21):
  day=now-timedelta(days=i)
  sources['Resmî Gazete '+day.strftime('%d.%m')]=day.strftime('https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/%Y/%m/%Y%m%d-4.htm')
 for r in previous:
  if r['source'].startswith('Resmî Gazete ') and r['source'] not in sources and source_domain(r['url'])=='resmigazete.gov.tr':
   sources[r['source']]=r['url']
 rss_pair=('Kariyer Kapısı',KARIYER_RSS)
 rss_name,rss_status,rss_found=retry_discovery(rss_pair,discover(rss_pair))
 rss_status['indexError']=rss_status['error']
 rss_search=catalog_links(rss_name,KARIYER_RSS,rss_status,rss_found,old_catalog,catalog,now)
 sources=register_rss_sources(sources,rss_search,previous,registry,fallback=bool(rss_status['indexError']))
 status={rss_name:rss_status};items={};found={rss_name:rss_found};changes={};read_count=0;iskur_fresh=set();iskur_stale=set()
 print(rss_name,rss_status,flush=True)
 expected=rss_index_targets(rss_search,sources,registry)
 with ThreadPoolExecutor(10) as pool:
  discoveries=list(pool.map(lambda p:discover_rss_indexes(p,registry.get('indexes',{}),expected),((n,u) for n,u in sources.items() if n!=rss_name)))
 # At most eight failed source indexes receive a second, bounded attempt.
 # Do not retry an access denial, invalid TLS certificate or a missing page.
 retry_indexes=retry_index_order(discoveries)
 with ThreadPoolExecutor(3) as pool:
  for i,result in zip(retry_indexes,pool.map(lambda i:retry_discovery((discoveries[i][0],sources[discoveries[i][0]]),discoveries[i]),retry_indexes)):
   discoveries[i]=result
 for name,st,links_ in discoveries:
   if st['error']=='İlgili ilan bağlantısı yok veya liste yapısı doğrulanamadı':st['error']='Duyuru listesi doğrulanamadı'
   iskur_fresh.update(st.pop('_fresh',[]));iskur_stale.update(st.pop('_stale',[]))
   live_urls={r[1] for r in links_}
   links_=catalog_links(name,sources[name],st,links_,old_catalog,catalog,now)
   cached_gazette.update(r[1] for r in links_ if r[1] not in live_urls)
   status[name]=st;found[name]=links_;print(name,st,flush=True)
   if name=='Kariyer Kapısı':continue
   for title,url,city,start,end in links_:
    if change_title(title):
     changes.setdefault(name,[]).append(title);continue
    if ok(url) and not re.search(r'ogretim uyesi|ogretim elemani|arastirma gorevlisi|yedek (?:aday|yerlestirme)|sonuclari hakkinda',norm(title)) and not regulation_url(url) and not re.search(NONJOB,norm(title)) and not re.search(r'merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu',norm(title)) and (not end or end>=today):
     items.setdefault(identity(url),(title,url,city,start,end,name))
 plans,extra=rss_plan(rss_search,sources,found,registry)
 live_rss={r[1] for r in rss_found}
 cached_rss_urls={v for u,(_,urls,_) in plans.items() if u not in live_rss for v in urls}- {v for u,(_,urls,_) in plans.items() if u in live_rss for v in urls}
 cached_rss_urls.difference_update(r[1] for n,entries in found.items() if n!=rss_name for r in entries)
 for v,item in extra.items():items[identity(v)]=item
 before_gazette=set(items)
 add_gazette_items(items,plans,registry,status,sources)
 for u in plans:
  route=registry.get('gazette',{}).get(parse_qs(urlparse(u).query).get('i',[''])[0])
  if u not in live_rss and route and identity(route[1]) not in before_gazette and identity(route[1]) in items:
   cached_gazette.add(route[1])
 withdrawn,previous_pending=iskur_previous_state(previous,status,iskur_fresh)
 # A missing listing is an important warning but not evidence of cancellation.
 # Re-read the original official PDF; never count an absent listing as open.
 iskur_stale.update(previous_pending|withdrawn)
 add_previous_items(items,previous,sources,found)
 # Put institution pages first. One host must not occupy all worker slots.
 known={r['url'] for r in previous}
 items=dict(sorted(items.items(),key=lambda x:(0 if x[1][1] in known else 1 if x[1][1] in extra else 2 if not x[1][-1].startswith('Resmî Gazete') else 3)))

 print('İncelenecek benzersiz bağlantı:',len(items),flush=True)
 rows={};metadata={};blocked=0;failures={};excluded=set()
 # Separate slow İŞKUR transfers from all other document workers.
 # Keep Gazette queues independent so slow institutional requests cannot
 # hold up daily issues. The same three-request host semaphore still applies.
 with ThreadPoolExecutor(6) as pool, ThreadPoolExecutor(3) as gazette_pool, ThreadPoolExecutor(1) as iskur_pool:
  iskur_items=[item for item in items.values() if source_domain(item[1])=='iskur.gov.tr']
  pending={item[1]:(gazette_pool if gazette_url(item[1]) else pool).submit(safe_inspect,item) for item in items.values() if source_domain(item[1])!='iskur.gov.tr'}
  batch=iskur_pool.submit(iskur_queue.run,iskur_items,known,safe_inspect,iskur_http.PACING)
  iskur_results,retried,recovered=batch.result()
  results={u:f.result() for u,f in pending.items()}
  results.update(iskur_results)
  rss_retried,rss_recovered=recover_rss_documents(results,items.values(),extra)
  other_urls={item[1] for item in items.values() if source_domain(item[1])!='iskur.gov.tr' and item[1] not in extra}
  other_retried,other_recovered=recover_rss_documents(results,items.values(),other_urls,rss_retried,12)
  for item in items.values():
   url=item[1]
   newrows,readable,miss,meta=results[url]
   st=status[item[-1]]
   if url in retried:st['retried']=st.get('retried',0)+1
   if url in recovered:st['recovered']=st.get('recovered',0)+1
   if url in rss_retried:st['rssRetried']=st.get('rssRetried',0)+1
   if url in rss_recovered:st['rssRecovered']=st.get('rssRecovered',0)+1
   if url in other_retried:st['documentRetried']=st.get('documentRetried',0)+1
   if url in other_recovered:st['documentRecovered']=st.get('documentRecovered',0)+1
   st['inspected']=st.get('inspected',0)+1
   st['read']=st.get('read',0)+int(readable)
   st['attachmentsOrTables']=st.get('attachmentsOrTables',0)+miss
   st['uncertain']=st.get('uncertain',0)+meta.get('unverified_candidates',0)
   if meta.get('placeUnknown'):st['placeUnknown']=st.get('placeUnknown',0)+meta['placeUnknown']
   status[item[-1]]['miss']+=int(not readable)+miss+int(meta.get('unverified_candidates',0)>0)
   read_count+=int(readable)
   original=next((t for t,u,*_ in found.get(item[-1],[]) if u==item[1]),item[0])
   if any(correction_related(original,c,item[-1]) for c in changes.get(item[-1],[])) or (
       not readable and any(r['url']==item[1] and ((item[3] and item[3]!=r['start']) or (item[4] and item[4]!=r['end'])) for r in previous)):
    blocked+=1;status[item[-1]]['miss']+=1;excluded.add(item[1])
   if not readable:
    failures[item[1]]=meta.get('error','Okunamadı')
    if failures[item[1]].startswith(('İŞKUR geçici bağlantı molası','İŞKUR erişimi durduruldu')):st['transportDeferred']=st.get('transportDeferred',0)+1
    st.setdefault('failed',[]).append(dict(cause=failures[item[1]],ref=identity(item[1])[:8]))
    print('Eksik belge',identity(item[1])[:8],item[-1],failures[item[1]],flush=True)
    continue
   if item[1] in excluded:continue
   newrows=[r for r in newrows if r.get('city') in TARGET_CITIES]
   # A readable landing page with an unreadable attachment is not a reliable
   # negative result. Never carry forward against fresh contrary evidence.
   if not newrows and miss and not meta.get('notjob') and not meta.get('conflict') and any(
       r['url']==item[1] and (not meta.get('start') or meta['start']==r['start']) and
       (not meta.get('end') or meta['end']==r['end']) for r in previous):
    failures[item[1]]='İlan eki tekrar okunamadı'
   st['openRoles']=st.get('openRoles',0)+len(newrows)
   metadata[item[1]]=(item[-1],meta)
   for row in newrows:
    if row['url'] in cached_rss_urls:
     row['recheckReason']='Kariyer Kapısı güncel dizini doğrulanamadı; kayıt önceki dizinden bulundu'
     row['lastVerified']=row['seen']
    if row['url'] in cached_gazette:
     row['recheckReason']='Resmî Gazete dizini yeniden doğrulanamadı; kayıt önceki dizinden bulundu'
     row['lastVerified']=row['seen']
    if row['url'] in iskur_stale and row['url'] not in iskur_fresh:
     row['recheckReason']='İlan PDF’si okundu; güncel İŞKUR il listesinde bulunamadı' if row['url'] in withdrawn else 'İlan PDF’si okundu; İŞKUR il listesi yeniden doğrulanamadı'
     row['lastVerified']=row['seen']
    rows[row['id']]=row
 # Separately read copies must never bypass a correction, a conflicting portal
 # reference or incompatible application dates on another trusted copy.
 for rss,(name,urls,method) in plans.items():
  if method!='seed' or not urls:continue
  guid=parse_qs(urlparse(rss).query).get('i',[''])[0]
  group=[u for u in urls if u==urls[0] or u in registry.get('copies',{}).get(guid,[])]
  if len(group)<2:continue
  canonical=next(iter(portal_links(rss)),rss)
  metas=[metadata[u][1] for u in group if u in metadata]
  periods={(m['start'],m['end']) for m in metas if m.get('dates')}
  clocks={m.get('clock') for m in metas if m.get('dates') and m.get('clock')}
  if any(u in excluded for u in group) or any(m.get('conflict') or (m.get('links') and canonical not in m['links']) for m in metas) or len(periods)>1 or len(clocks)>1:
   newly=set(group)-excluded;excluded.update(group);blocked+=len(newly)
   status[name]['miss']+=len(newly)
 for rss,(name,urls,method) in plans.items():
  conflict=cross_source_conflict(rss,name,urls,registry,metadata,excluded)
  # Explicit matching institution corrections also apply to its gazette copy.
  if name and any(correction_related(next((t for t,u,*_ in rss_search if u==rss),''),c,name) for c in changes.get(name,[])):
   route=registry.get('gazette',{}).get(parse_qs(urlparse(rss).query).get('i',[''])[0])
   if route and route[0]==name:conflict.add(route[1])
  newly=conflict-excluded
  excluded.update(conflict);blocked+=len(newly)
  if newly and name in status:status[name]['miss']+=len(newly)
 keep_unreadable(previous,rows,failures,excluded,now)
 for row in rows.values():
  if row['url'] in withdrawn and row.get('recheckReason') and 'güncel İŞKUR' not in row['recheckReason']:
   row['recheckReason']='Güncel İŞKUR il listesinde bulunamadı; '+row['recheckReason']
 publish(status,{u:p for u,p in plans.items() if u in live_rss},found,registry,metadata,failures,excluded,rows,sources,blocked,len(items),read_count,path,catalog)

def detail_match(title,meta,name):
 if meta.get('notjob') or not meta.get('dates'):return False
 words=signature(title.split(' - ',1)[-1],name)-set('hakkinda ilanlari duzeyinde duyurusu duyuru rektorlugunden adedi adet ile icin ve'.split())
 head=meta.get('headline','')
 numbers={w for w in words if w.isdigit()}
 distinctive={w for w in words if w.isalpha() and len(w)>3}
 if not distinctive or not all(re.search(r'\b'+w+r'\b',head) for w in numbers):return False
 if not numbers and len(distinctive)<3:return False
 if not all(w in head.split() for w in distinctive):return False
 return bool(distinctive & set(key(meta['title']).split()))

def resolve_rss(name,rss,title,urls,method,sources,metadata,excluded,copies=()):
 canonical=next(iter(portal_links(rss)),rss)
 domain=source_domain(sources[name])
 trusted=[u for u in urls if (u==urls[0] or u in copies) and source_domain(u)==domain] if method=='seed' else []
 for u in trusted:
  if u in excluded:return [u]
  if u in metadata and metadata[u][1].get('links') and canonical not in metadata[u][1]['links']:return [u]
 def complete(u,m):
  return u not in excluded and not m.get('notjob') and m.get('dates') and m.get('criteria') and not m.get('missing')
 ready=[u for u in trusted if u in metadata and metadata[u][0]==name and complete(u,metadata[u][1])]
 if len(ready)>1:
  versions={(metadata[u][1].get('start'),metadata[u][1].get('end')) for u in ready}
  clocks={metadata[u][1].get('clock') for u in ready if metadata[u][1].get('clock')}
  if len(versions)>1 or len(clocks)>1:return ready
 # A matching GUID on a freshly read official page is the strongest proof.
 exact=[u for u,(n,m) in metadata.items() if source_domain(u)==domain and canonical in m.get('links',set())]
 if exact:
  if any(u in excluded for u in exact):return [u for u in exact if u in excluded][:1]
  ready=[u for u in exact if complete(u,metadata[u][1])]
  exact=ready or exact
  if len(exact)>1:
   versions={(metadata[u][1].get('start'),metadata[u][1].get('end'),metadata[u][1].get('clock'),metadata[u][1].get('headline')) for u in exact}
   if len(versions)==1:return [urls[0] if urls and urls[0] in exact else exact[0]]
  return exact
 # Never recover around a known correction/withdrawal or conflicting portal GUID.
 if method=='seed' and urls:
  seed=urls[0]
  if seed in excluded:return [seed]
  if seed in metadata:
   m=metadata[seed][1]
   if m.get('links') and canonical not in m['links']:return [seed]
   if complete(seed,m):return [seed]
  if ready:return ready[:1]
 if method=='title' and len(urls)==1:
  u=urls[0]
  if u in excluded or u in metadata and complete(u,metadata[u][1]):return [u]
 # A retry can use only uniquely matching, complete institutional evidence.
 alternatives=[u for u,(n,m) in metadata.items() if n==name and source_domain(u)==domain and complete(u,m) and not m.get('links') and detail_match(title,m,name)]
 if len(alternatives)==1:return alternatives
 if method=='seed' and urls:return urls[:1]
 if method=='title' and len(urls)==1:return urls
 return alternatives

def publish(status,plans,found,registry,metadata,failures,excluded,rows,sources,blocked,inspected,read_count,path,catalog=None):
 at=datetime.now(ZoneInfo('Europe/Istanbul'))
 def eligible(r):
  return opened(r) or later_today(r['start'],r['end'],r.get('clock',''),r.get('conflict',False),at,r.get('opening',''))
 def pending_day(r):
  return last_day_unknown(r['start'],r['end'],r.get('clock',''),r.get('conflict',False),at)
 def opened(r):
  return active_window(r['start'],r['end'],r.get('clock',''),r.get('conflict',False),at,r.get('opening',''))=='active'
 stats=status.setdefault('Kariyer Kapısı',dict(count=0,miss=0,error='',url=KARIYER_RSS))
 audit=[];reasons=Counter();used=set();notices=[];active=0;resolved=0;criteria=0
 titles={v:t for t,v,*_ in found.get('Kariyer Kapısı',[])}
 gazette_verified=0
 for rss,(name,urls,method) in plans.items():
  def reject(cause):
   reasons[cause]+=1
   # A separate public copy can help diagnose coverage. It never proves an RSS match.
   support=any(n=='SBB' and name and key(m['title']).startswith(key(name)+' ') and m.get('dates') and not m.get('notjob') for n,m in metadata.values())
   audit.append(dict(secondary=support,issuer=name or titles.get(rss,'').split(' - ')[0][:90],reason=cause,ref=identity(rss)[:8]))
   print('RSS kontrolü',identity(rss)[:8],titles.get(rss,'')[:160],cause,flush=True)
  canonical=next(iter(portal_links(rss)),rss)
  if not name:reject('Kurum bulunamadı');continue
  selected=resolve_rss(name,rss,titles.get(rss,''),urls,method,sources,metadata,excluded,registry.get('copies',{}).get(parse_qs(urlparse(rss).query)['i'][0],[]))
  # Prefer the issuer's own document. If it is inaccessible or incomplete,
  # reuse only corroborated official-gazette evidence, never a third-party copy.
  fallback=False
  direct_ok=len(selected)==1 and selected[0] not in excluded and selected[0] in metadata and source_document_complete(metadata[selected[0]][1])
  direct_conflict=any(v in excluded or (v in metadata and (metadata[v][1].get('conflict') or (metadata[v][1].get('links') and canonical not in metadata[v][1]['links']))) for v in selected)
  if len(selected)<=1 and not direct_ok and not direct_conflict:
   alternate=gazette_choice(name,rss,titles.get(rss,''),registry,metadata,excluded)
   if len(alternate)==1:
    selected=alternate;fallback=True
   elif not alternate and (not selected or selected[0] not in metadata):
    partial=gazette_choice(name,rss,titles.get(rss,''),registry,metadata,excluded,False)
    if len(partial)==1:selected=partial;fallback=True
  if len(selected)!=1:reject('Birden çok olası duyuru' if selected else 'Kurum listesi okunamadı' if status.get(name,{}).get('error') and not found.get(name) else 'Aynı duyuru bulunamadı');continue
  v=selected[0]
  if v in excluded:reject('Düzeltme veya iptal kontrolü');continue
  if v not in metadata:reject(failures.get(v,'Kurum ilanı okunamadı'));continue
  n,m=metadata[v]
  if ((n!=name and canonical not in m.get('links',set())) or source_domain(v)!=source_domain(sources[name])) and not fallback or v in used or (m.get('links') and canonical not in m['links']):
   reject('Kurum veya kayıt uyuşmadı');continue
  if m.get('notjob'):
   reject('Geçerli alım duyurusu doğrulanamadı');continue
  if not m['dates']:
   reject('Başvuru süresi yayıma bağlı; kesin tarih doğrulanamadı' if m.get('relativePeriod') else 'Başvuru dönemi doğrulanamadı');continue
  if m.get('missing'):
   reject('İlan eki veya tablosu eksik');continue
  if not m.get('criteria'):
   reject('Mezuniyet veya başvuru şartları okunamadı');continue
  used.add(v);resolved+=1;gazette_verified+=int(fallback)
  if not eligible(m):continue
  active+=int(opened(m))
  if opened(m) and m.get('criteria') and not m.get('missing'):criteria+=1
  matching=[r for r in rows.values() if r['url']==v and eligible(r)]
  for row in matching:row['kariyer']=rss;row['verification']='Resmî Gazete’deki kurum ilanı' if fallback else 'Kurumun asıl ilanı'
  if matching or m.get('psychOnly'):continue
  guid=parse_qs(urlparse(rss).query)['i'][0]
  evidence=registry.get('notes',{}).get(guid,{})
  note=evidence.get('note','') if [m['start'],m['end']]==evidence.get('range') and not m['missing'] and m['criteria'] else ''
  notices.append(dict(id=identity(v),source=name,url=v,kariyer=rss,city=m.get('city',''),district=m.get('district',''),sourceCity=m.get('sourceCity',''),title=titles.get(rss,m['title']).split(' - ',1)[-1][:170],start=m['start'],end=m['end'],clock=m['clock'],opening=m['opening'],verifiedDates=True,note=note,complete=bool(m['criteria'] and not m['missing']),document=next(iter(registry.get('attachments',{}).get(v,[])),'') if not m['missing'] else ''))
 stats.update(miss=len(plans)-resolved,verified=resolved,gazetteVerified=gazette_verified,active=active,criteria=criteria,reasons=dict(reasons),audit=audit)
 if reasons and not stats.get('error'):stats['error']='Bazı kurum kayıtları doğrulanamadı'
 unique=deduplicate([r for r in rows.values() if (eligible(r) or pending_day(r)) and r['url'] not in excluded and r.get('city') in TARGET_CITIES and r.get('kind') in ('PDR','İdari')],sources,registry.get('aliases',{}))
 order=lambda r:(r['end'],r['clock'] or '23:59',r['source'])
 pending=[]
 for r in unique:
  if pending_day(r):
   pending.append(dict(r,recheckReason=r.get('recheckReason') or 'Son başvuru günü; kapanış saati belirtilmemiş',lastVerified=r.get('lastVerified') or r['seen']))
 unique=[r for r in unique if not pending_day(r)]
 timed={'rows':[r for r in unique if not opened(r)],'notices':[]}
 unique=[r for r in unique if opened(r)]
 notices=[]
 data=dict(version=9,iskurTransport=4,rssTransport=3,coverageRevision=3,coverage=critical_coverage(status),criticalCatalog=catalog or {},scope=list(TARGET_CITIES),timed=timed,pending=sorted(pending,key=order),updated=at.strftime('%d.%m.%Y %H:%M'),generated=at.isoformat(),sources=status,rows=sorted(unique,key=order),notices=sorted(notices,key=order),inspected=inspected,readable=read_count,correctionBlocked=blocked)
 if not read_count:raise RuntimeError('Hiçbir belge okunamadı, yayın durduruldu.')
 # Keep published JS compact and expose missing coverage in the Actions summary.
 report=os.environ.get('GITHUB_STEP_SUMMARY')
 if report and catalog is not None:
  cov=data['coverage']
  issues=sum(bool(x.get('error') or x.get('miss')) for x in status.values())
  with open(report,'a',encoding='utf8') as out:
   print('## Kamuİzle — '+data['updated'],file=out)
   print(f"\n{read_count}/{inspected} belge okundu. {issues} kaynakta eksik var.\n",file=out)
   print(f"Kariyer Kapısı: {resolved}/{len(plans)} doğrulandı. Resmî Gazete: {cov['gazetteAvailable']}/{cov['gazetteTotal']} dizin.",file=out)
   if cov['criticalIncomplete']:print('::warning::Kritik ilan dizinlerinde eksik var')
   if reasons:print('\n'+ ' · '.join(f'{k}: {v}' for k,v in reasons.most_common()),file=out)
 tmp=path.with_suffix('.tmp')
 tmp.write_text('window.DATA='+json.dumps(data,ensure_ascii=False,separators=(',',':')))
 tmp.replace(path)
 print('RSS kurum doğrulama:',resolved,'/',len(plans),'aktif:',active,'nedenler:',dict(reasons),flush=True)
 print('Kadro:',len(unique),'diğer açık kurum ilanı:',len(notices),'okunan:',read_count,'/',inspected,flush=True)
if __name__=='__main__':main()


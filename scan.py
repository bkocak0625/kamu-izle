import re,json,subprocess as sp,tempfile,os,hashlib,sys,threading
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urljoin,urlparse,quote,urlencode,urldefrag,parse_qs
from concurrent.futures import ThreadPoolExecutor
from lxml import html, etree
from documents import html_tables, office, pdf_tables
from positions import candidates, ROLE
from rules import norm,date,dates,publication,classify,candidate_title,SKIP,NONJOB,MONTHS,RECRUIT
now=datetime.now(ZoneInfo('Europe/Istanbul'))
today=now.date().isoformat()
recent=(now-timedelta(days=30)).date().isoformat()
def ok(u):
 h=urlparse(u)
 host=h.hostname or ''
 return h.scheme=='https' and not h.username and not h.password and (host.endswith(('.gov.tr','.bel.tr','.edu.tr')) or host in ('ankaraka.org.tr','www.ankaraka.org.tr','ika.org.tr','www.ika.org.tr'))
def get(u):
 if not ok(u):raise ValueError('Resmî alan adı değil')
 p=sp.run(['curl','--proto','=https','--proto-redir','=https','-fsSL','--connect-timeout','10','--max-time','25','--max-filesize','25000000','-A','KamuIzle/2.0 (public recruitment announcements)','-e',urljoin(u,'/'),quote(u,safe=':/?=&%+;,@')],capture_output=True)
 if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace')[-220:].strip() or f'curl {p.returncode}')
 return p.stdout
def doc(b):
 try:return html.fromstring(b.decode('utf-8-sig'))
 except UnicodeDecodeError:return html.fromstring(b.decode('cp1254','replace'))
def txt(a):return ' '.join(' '.join(a.itertext()).split())
def pdf(b):
 with tempfile.TemporaryDirectory() as d:
  f=Path(d)/'in.pdf';f.write_bytes(b)
  t=sp.check_output(['pdftotext','-layout',str(f),'-'],timeout=35,stderr=sp.DEVNULL).decode(errors='replace')
  if len(t.strip())<100:
   sp.run(['pdftoppm','-l','8','-scale-to','1700','-gray',str(f),d+'/p'],timeout=55,check=True,stderr=sp.DEVNULL)
   for img in sorted(Path(d).glob('*.pgm')):
    t+='\n'+sp.check_output(['tesseract',str(img),'stdout','-l','tur+eng'],timeout=40,stderr=sp.DEVNULL).decode()
  if len(t.strip())<100:raise ValueError('PDF metni okunamadı')
  return t
def render(u):
 from playwright.sync_api import sync_playwright
 with sync_playwright() as pw:
  br=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
  try:
   page=br.new_page()
   response=page.goto(u,wait_until='domcontentloaded',timeout=25000)
   if response and response.status>=400:raise ValueError('HTTP '+str(response.status))
   try:
    if 'kariyerkapisi.gov.tr' in u and 'ilandetay' in u.lower():
     page.wait_for_function("document.title.trim() !== 'Kariyer Kapısı' && document.body.innerText.length > 250",timeout=14000)
    else:page.wait_for_load_state('networkidle',timeout=12000)
   except Exception:pass
   return doc(page.content().encode())
  finally:br.close()
def read(u,depth=0):
 b=get(u)
 if b.startswith(b'%PDF'):
  body=pdf(b);tables=[];miss=0
  if re.search(ROLE,norm(body)):
   try:tables,miss=pdf_tables(b)
   except Exception:miss=1
  return body,miss,tables
 if b.startswith(b'PK'):
  body,tables=office(b);return body,0,tables
 a=doc(b)
 if urlparse(u).hostname=='kariyerkapisi.gov.tr' and 'ilandetay' in u.lower():
  a=render(u)
  kariyer_title=' '.join(a.xpath('//title/text()'))
  if not kariyer_title.strip() or norm(kariyer_title)=='kariyer kapisi' or len(txt(a.xpath('//body')[0] if a.xpath('//body') else a))<250:
   raise ValueError('RSS ilanı bulundu; Kariyer Kapısı ayrıntısı yüklenmedi')
 for n in a.xpath('//script|//style|//header|//footer|//nav'):n.drop_tree()
 main=a.xpath('//article|//main|//*[@id="content"]')
 body=max(main,key=lambda n:len(txt(n))) if main else a
 # Boundaries are preserved for headings and criteria.
 lines=body.xpath('.//h1|.//h2|.//h3|.//h4|.//p|.//li|.//tr')
 s='\n'.join(txt(n) for n in lines) if lines else txt(body)
 if len(s)<150:s=txt(body)
 # Preserve public application links that are rendered as 'click here'.
 for href in body.xpath('.//a/@href'):
  v=urljoin(u,href)
  if ok(v) and urlparse(v).hostname in ('kariyerkapisi.gov.tr','www.turkiye.gov.tr','turkiye.gov.tr','isealimkariyerkapisi.cbiko.gov.tr'):
   s+='\nBaşvuru bağlantısı: '+v
 tables=html_tables(body);miss=0;seen=set()
 if not depth:
  for link in body.xpath('.//a/@href|.//iframe/@src|.//embed/@src|.//object/@data'):
   v=urljoin(u,link)
   if not re.search(r'\.(?:pdf|docx|xlsx)(?:$|[?#])',v,re.I) or not ok(v) or v in seen:continue
   if len(seen)>=12:miss+=1;break
   seen.add(v)
   try:part,partial,tt=read(v,1);s+='\n'+part;tables.extend(tt);miss+=partial
   except Exception as e:miss+=1;print('Ek okunamadı:',v,str(e)[:140],flush=True)
 if len(s)<100 or 'aradiginiz sayfa bulunamadi' in norm(s):raise ValueError('İlan metni okunamadı')
 return s,miss,tables
def range_sbb(t):
 # The list may include yearless day/month values; they are hints only.
 ds=[]
 for day,mo in re.findall(r'(\d{1,2}) +([a-z]+)',norm(t)):
  if mo in MONTHS:
   n=MONTHS.index(mo)+1;y=now.year+int(n<now.month-6)-int(n>now.month+6)
   ds.append(date(f'{day}.{n}.{y}'))
 return ds[-2:] if len(ds)>=2 else ['','']
REGULATION=r'/mevzuat(?:/|$)|/yonetmelik(?:/|$)|/atama-islemleri(?:/|$)|/kanunlar(?:/|$)|/genelgeler(?:/|$)|/y[oö]nergeler(?:/|$)|/formlar(?:/|$)'
VACANCY=r'(?:personel|memur|isci|danisman|katip|katib|isletmen|gorevli|uzman).{0,75}(?:alim|alimi|istihdam|giris sinav|yarisma sinav)|(?:alim|istihdam).{0,50}(?:ilan|duyuru)|(?:alimi yapilacak|personel alinacak|personel alinacaktir|memur alinacaktir)'
CHANGE=r'(?:ilan|alim|basvuru).{0,65}(?:iptal(?:i| edilmistir| edilmesi| edildi)|duzeltme|sure uzatim|uzatilmistir)|(?:iptal|duzeltme).{0,60}(?:ilan|alim)'
def regulation_url(u):
 return bool(re.search(REGULATION,norm(urlparse(u).path)))
def recruitment_title(t):
 n=norm(t)
 return bool(re.search(VACANCY,n) and not re.search(NONJOB,n))
def change_title(t):
 return bool(re.search(CHANGE,norm(t)))
def generic_links(a,u):
 for l in a.xpath('//a[@href]'):
  title=txt(l);v=urljoin(u,l.get('href'))
  if len(title)<10:continue
  if not regulation_url(v) and (recruitment_title(title) or change_title(title)):
   pub=publication(title)
   if pub and pub<recent:continue
   if ok(v) and urldefrag(v)[0]!=urldefrag(u)[0]:yield title,v,'','',''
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
 a=doc(get(u))
 if name=='SBB':
  listing=a.xpath('//*[@id="nav2"]//a[@href]')
  if not listing:raise ValueError('SBB liste yapısı bulunamadı')
  for l in listing:
   title=txt(l);start,end=range_sbb(title)
   if candidate_title(title):yield title,urljoin(u,l.get('href')),'',start,end
 elif name.startswith('İŞKUR'):
  pages=[(u,'',a)]
  for g in a.xpath('//*[@data-iladi and @data-count]'):
   if not g.get('data-count','').isdigit() or int(g.get('data-count'))==0:continue
   city=g.get('data-iladi')
   pages.append((u+'?'+urlencode(dict(idId=g.get('id'),il=city)),city,None))
  pages.sort(key=lambda p:p[1] not in ('Ankara','Antalya','Eskişehir'))
  for v,city,page in pages:
   if page is None:
    try:page=doc(get(v))
    except Exception:errors.append(city);continue
   rows=page.xpath('//*[@data-file-url]')
   if city and not rows:errors.append(city)
   for l in rows:
    td=l.xpath('./td')
    if len(td)<2:errors.append('satır');continue
    title=txt(td[1])+' · '+txt(td[0]).split('(')[0].strip()
    yield title,urljoin(v,l.get('data-file-url')),city,'',date(txt(td[0]))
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
  if not candidates and ('{{' in txt(a) or name=='Antalya BB'):
   candidates=list(generic_links(render(u),u))
  # Follow actual institution navigation to a bounded number of announcement pages.
  # Do not infer an institution from the exam/address city or crawl arbitrary domains.
  local_host=urlparse(u).hostname or ''
  def domain(h):
   return '.'.join((h or '').split('.')[-3:]) if (h or '').endswith(('.gov.tr','.edu.tr','.bel.tr','.org.tr')) else h
  nav=[]
  for l in a.xpath('//a[@href]'):
   label=norm(txt(l));v=urljoin(u,l.get('href'))
   if re.fullmatch(r'(?:tum |guncel )?(?:duyurular|ilanlar|personel alim ilanlari|personel daire baskanligi|insan kaynaklari(?: ve egitim dairesi)?|kariyer|is ilanlari)',label) and ok(v) and domain(urlparse(v).hostname)==domain(local_host) and not regulation_url(v) and urldefrag(v)[0]!=urldefrag(u)[0] and v not in nav:
    nav.append(v)
  if not candidates:
   for v in nav[:3]:
    try:candidates.extend(generic_links(doc(get(v)),v))
    except Exception as e:errors.append(str(e)[:120])
  candidates=list(dict.fromkeys(candidates))
  if not candidates:errors.append('İlgili ilan bağlantısı yok veya liste yapısı doğrulanamadı')
  if len(candidates)>55:errors.append('55 bağlantı sınırı')
  yield from candidates[:55]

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
 a=signature(original,name);b=signature(change,name)-set('iptal iptali edilmistir edildi edilmesi duzeltme uzatilmistir sure uzatim'.split())
 if a and b:return bool(a&b)
 return bool(re.search(r'sozlesmeli personel|memur|isci',norm(original)) and re.search(r'sozlesmeli personel|memur|isci',norm(change)))
def deduplicate(rows,sources,aliases):
 out={};keys={}
 for row in rows:
  n=issuer(row['title'],sources,aliases) or (row['source'] if row['source'] in sources and not row['source'].startswith(('İŞKUR','Resmî Gazete')) and row['source'] not in ('SBB','ÖSYM') else '')
  sig=(n,norm(row['role']),norm(row.get('positionCode','')),row['start'],row['end'],norm(row['excerpt']))
  if not n or sig not in keys:
   out[row['id']]=row
   if n:keys[sig]=row['id']
   continue
  old=out[keys[sig]]
  # Prefer an institutional page over its independent official-gazette duplicate.
  if (bool(row.get('kariyer')),not row['source'].startswith('Resmî Gazete'))>(bool(old.get('kariyer')),not old['source'].startswith('Resmî Gazete')):
   out.pop(old['id']);out[row['id']]=row;keys[sig]=row['id']
 return list(out.values())
def rss_plan(feed,sources,found,registry):
 plans={}; extra={}
 for title,url,*_ in feed:
  guid=parse_qs(urlparse(url).query).get('i',[''])[0]
  name=issuer(title,sources,registry.get('aliases',{}))
  # Explicit, manually corroborated public links are tied to this GUID only.
  seed=registry.get('seeds',{}).get(guid)
  if seed and seed[0] in sources and ok(seed[1]) and source_domain(seed[1])==source_domain(sources[seed[0]]):
   name=seed[0];v=seed[1]
   extra[v]=(title,v,'','','',name);plans[url]=(name,[v],'seed');continue
  if not name:
   plans[url]=('',[],'unmapped');continue
  own=[x for x in found.get(name,[]) if ok(x[1]) and source_domain(x[1])==source_domain(sources[name])]
  matched=[x[1] for x in own if title_match(title,x[0],name)]
  # Every own-domain listing that is actually read can still yield an exact RSS backlink.
  plans[url]=(name,list(dict.fromkeys(matched)), 'title' if len(set(matched))==1 else 'ambiguous')
 return plans,extra
def start_clock(body,a):
 if not a:return ''
 # Require explicit opening wording near the date; do not reuse a closing/exam clock.
 for m in re.finditer(r'(?:basvurular(?:i)?|basvuru baslangic(?: tarihi)?|basvuru baslayis(?: tarihi)?)\s*[: ]*('+r'\d{1,2}[./-]\d{1,2}[./-]20\d{2}'+r')\s*(?:tarihinde|tarihinden)?\s*(?:saat\s*)?([0-2]?\d[:.]\d{2})',norm(body)):
  if date(m[1])==a:return m[2].replace('.',':').zfill(5)
 return ''
def active_window(a,b,clock,conflict,at,opening=''):
 if conflict or not a or not b or a>b:return 'unknown'
 d=at.date().isoformat()
 if a>d or (a==d and opening and opening>at.strftime('%H:%M')):return 'upcoming'
 if b<d or (b==d and clock and clock<=at.strftime('%H:%M')):return 'expired'
 if b==d and not clock:return 'unknown'
 return 'active'
def identity(u):return hashlib.sha256(urldefrag(u)[0].encode()).hexdigest()[:18]
def inspect(item):
 title,url,sourcecity,start,end,name=item
 try:body,miss,tables=read(url)
 except Exception as e:
  print('Belge okunamadı:',url,str(e)[:160],flush=True)
  return [],False,0,{}
 results=[]
 try:extra_docs=json.loads(Path('rss_routes.json').read_text()).get('attachments',{}).get(url,[])
 except (OSError,ValueError):extra_docs=[]
 for v in extra_docs:
  try:
   part,pm,tt=read(v,1)
   if key(name) not in key(part[:1500]):raise ValueError('Ek belge kurum adı doğrulanamadı')
   body+='\n'+part;tables.extend(tt);miss+=pm
  except Exception as e:
   miss+=1;print('Resmî ilan eki okunamadı:',v,str(e)[:120],flush=True)
 da,db,dc,df=dates(body)
 meta={'unverified_candidates':0,'window':active_window(da,db,dc,df,now,start_clock(body,da)),'dates':bool(da and db and not df),'criteria':bool(re.search(r'mezun|aranan nitelikler|aranan sartlar|ozel sartlar|ogrenim durumu',norm(body)) and re.search(r'kpss|basvuru sart|pozisyon|kadro',norm(body))),'links':set(re.findall(r'https://kariyerkapisi\.gov\.tr/IlanDetay\?i=[a-fA-F0-9-]+',body,re.I))}
 if regulation_url(url) or change_title(title) or re.search(NONJOB,norm(title)) or not (recruitment_title(title) or re.search(VACANCY,norm(body[:3500]))):
  return [],True,miss,dict(meta,window='unknown',dates=False,notjob=True)
 for result,code,quota,location,criteria in candidates(title,body,tables):
  a,b,clock,conflict=dates(criteria)
  if not a and not b and not conflict:a,b,clock,conflict=da,db,dc,df
  elif not conflict:
   a=a or da;b=b or db;clock=clock or dc;conflict=df or bool(da and a!=da or db and b!=db)
  rs=a;re_=b
  if b and end and b!=end:conflict=True
  if a and start and a!=start:conflict=True
  at=now
  if today!=at.date().isoformat():at=datetime.fromisoformat(today+'T'+at.strftime('%H:%M')).replace(tzinfo=at.tzinfo)
  opening=start_clock(body,a)
  window=active_window(a,b,clock,conflict,at,opening)
  if window!='active':
   meta['unverified_candidates']+=int(window=='unknown');continue
  if miss:result['checks'].append('Bazı ilan ekleri okunamadı')
  # Common conditions may apply to all rows; never assume they are fulfilled.
  result['notice']='Genel şartlar ve varsa düzeltme ilanını kontrol et.'
  city='';district=''
  provinces=json.loads(Path('provinces.json').read_text())
  loc=location or ''
  if not loc:
   m=re.search(r'(?:görev yeri|görev yapılacak yer|çalışma yeri|istihdam yeri|görev yapılacak il|istihdam edileceği il)\s*[:\-]\s*([^\n;]+)',criteria,re.I)
   if m:loc=m[1]
  if loc:
   m=re.match(r'([A-Za-zÇĞİÖŞÜçğıöşü]+)(?:\s*[/\-]\s*([A-Za-zÇĞİÖŞÜçğıöşü]+))?',loc)
   if m and norm(m[1]) in {norm(p) for p in provinces}:
    city=next(p for p in provinces if norm(p)==norm(m[1]));district=m[2] or ''
  if not city:result['checks'].append('Görev yeri doğrulanmalı')
  if name=='İŞKUR işçi':result['status']='İşçi / şirket'
  apply=''
  for m in re.finditer(r'https?://[^\s<>()"\']+',body):
   v=m[0].rstrip('.,;')
   if ok(v) and ('kariyerkapisi.gov.tr' in v or 'turkiye.gov.tr' in v):apply=v;break
  uid=identity(url+'?position='+norm(code or result['role']+' '+criteria))
  result['excerpt']=re.sub(r'\b\d{7,}\b|\S+@\S+','…',result['excerpt'])
  results.append(dict(result,clock=clock,opening=opening,positionCode=code,title=title[:150]+' · '+result['role']+(' ('+code+')' if code else ''),url=url,city=city,district=district,sourceCity=sourcecity,start=rs,end=re_,source=name,id=uid,quota=quota if quota.isdigit() else '',apply=apply,version=4,verifiedDates=True,seen=today))
 return results,True,miss,meta

def discover(pair):
 name,u=pair;errors=[];found=[]
 if name=='Kariyer Kapısı':u=KARIYER_RSS
 try:
  found=list(links(name,u,errors))
  err='; '.join(errors[:3])+(' (+'+str(len(errors)-3)+')' if len(errors)>3 else '') if errors else ''
  if not found and not err:err='Liste boş veya bağlantılar doğrulanamadı'
 except Exception as e:err=str(e)[:240] or type(e).__name__
 return name,dict(url=u,count=len(found),error=err,miss=0),found

def main():
 sources=json.loads(Path('sources.json').read_text())
 registry=json.loads(Path('rss_routes.json').read_text())
 path=Path('docs/data.js')
 # Keep the full recent window each day (no stale, unverifiable rows from older runs).
 for i in range(21):
  day=now-timedelta(days=i)
  sources['Resmî Gazete '+day.strftime('%d.%m')]=day.strftime('https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/%Y/%m/%Y%m%d-4.htm')
 status={};items={};found={};changes={};read_count=0
 with ThreadPoolExecutor(4) as pool:
  for name,st,links_ in pool.map(discover,sources.items()):
   status[name]=st;found[name]=links_;print(name,st,flush=True)
   if name=='Kariyer Kapısı':continue
   for title,url,city,start,end in links_:
    if change_title(title):
     changes.setdefault(name,[]).append(title);continue
    if ok(url) and not regulation_url(url) and not re.search(NONJOB,norm(title)) and not re.search(r'merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu',norm(title)) and (not end or end>=today):
     items.setdefault(identity(url),(title,url,city,start,end,name))
 plans,extra=rss_plan(found.get('Kariyer Kapısı',[]),sources,found,registry)
 for v,item in extra.items():items[identity(v)]=item
 print('İncelenecek benzersiz bağlantı:',len(items),flush=True)
 rows={};metadata={};blocked=0
 with ThreadPoolExecutor(5) as pool:
  for item,(newrows,readable,miss,meta) in zip(items.values(),pool.map(inspect,items.values())):
   status[item[-1]]['miss']+=int(not readable)+miss+int(meta.get('unverified_candidates',0)>0)
   read_count+=int(readable)
   if readable:metadata[item[1]]=(item[-1],meta)
   for row in newrows:
    # An unresolved same-source cancellation/correction must not be represented as an active advert.
    if any(correction_related(item[0],c,item[-1]) for c in changes.get(item[-1],[])):
     blocked+=1;status[item[-1]]['miss']+=1;continue
    rows[row['id']]=row
 rssstat=status.get('Kariyer Kapısı',{})
 resolved=0;active=0;unmapped=0
 for rss,(name,urls,method) in plans.items():
  if not name:unmapped+=1;continue
  exact=[v for v,(n,m) in metadata.items() if n==name and rss in m.get('links',set())]
  corroborated=exact or (urls if method=='seed' and len(urls)==1 else urls if method=='title' and len(urls)==1 else [])
  valid=[v for v in corroborated if v in metadata and metadata[v][1].get('dates') and metadata[v][1].get('criteria') and not metadata[v][1].get('notjob')]
  if len(valid)!=1:continue
  v=valid[0];resolved+=1;active+=int(metadata[v][1]['window']=='active')
  for row in rows.values():
   if row['url']==v:row['kariyer']=rss;row['verification']='Kurumun asıl ilanı'
 rssstat.update(miss=len(plans)-resolved,verified=resolved,active=active,unmapped=unmapped)
 if len(plans)>resolved:rssstat['error']='Bazı RSS ilanlarının kurum sayfası veya başvuru tarihleri doğrulanamadı'
 # Strictly publish only currently confirmed active rows; no stale archive on the public feed.
 unique=deduplicate(rows.values(),sources,registry.get('aliases',{}))
 data=dict(version=4,updated=datetime.now(ZoneInfo('Europe/Istanbul')).strftime('%d.%m.%Y %H:%M'),sources=status,rows=unique,inspected=len(items),readable=read_count,correctionBlocked=blocked)
 path.write_text('window.DATA='+json.dumps(data,ensure_ascii=False))
 print('RSS kurum doğrulama:',resolved,'/',len(plans),'aktif:',active,'kurumu eşleşmeyen:',unmapped,flush=True)
 print('Kayıt:',len(unique),'Kaynak uyarısı:',sum(bool(v['error'] or v['miss']) for v in status.values()),flush=True)
if __name__=='__main__':main()

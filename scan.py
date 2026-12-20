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
 return h.scheme=='https' and (h.hostname or '').endswith(('.gov.tr','.bel.tr','.edu.tr'))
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
 main=a.xpath('//main|//article')
 body=max(main,key=lambda n:len(txt(n))) if main else a
 # Boundaries are preserved for headings and criteria.
 lines=body.xpath('.//h1|.//h2|.//h3|.//h4|.//p|.//li|.//tr')
 s='\n'.join(txt(n) for n in lines) if lines else txt(body)
 if len(s)<150:s=txt(body)
 tables=html_tables(body);miss=0;seen=set()
 if not depth:
  for link in a.xpath('//a/@href|//iframe/@src'):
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
def generic_links(a,u):
 for l in a.xpath('//a[@href]'):
  title=txt(l);v=urljoin(u,l.get('href'))
  if len(title)<10:continue
  if candidate_title(title) and (re.search(RECRUIT,norm(title)) or re.search(r'personel|memur|isci|psikolojik danis|katip|katib|isletmen',norm(title))):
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
  if not candidates and name.endswith('Belediyesi'):
   # Official listing links from the municipality homepage, at most one level deep.
   for l in a.xpath('//a[@href]'):
    if norm(txt(l)) in ('duyurular','tum duyurular','guncel duyurular','ilanlar','personel alim ilanlari'):
     v=urljoin(u,l.get('href'))
     if ok(v) and urlparse(v).hostname==urlparse(u).hostname and urldefrag(v)[0]!=urldefrag(u)[0]:
      try:candidates=list(generic_links(doc(get(v)),v))
      except Exception as e:errors.append(str(e)[:120])
      break
  if not candidates:errors.append('İlgili ilan bağlantısı yok veya liste yapısı doğrulanamadı')
  if len(candidates)>55:errors.append('55 bağlantı sınırı')
  yield from candidates[:55]

def identity(u):return hashlib.sha256(urldefrag(u)[0].encode()).hexdigest()[:18]
def inspect(item):
 title,url,sourcecity,start,end,name=item
 try:body,miss,tables=read(url)
 except Exception as e:
  print('Belge okunamadı:',url,str(e)[:160],flush=True)
  return [],False,0
 results=[]
 for result,code,quota,location,criteria in candidates(title,body,tables):
  a,b,clock,conflict=dates(criteria)
  if not a and not b and not conflict:a,b,clock,conflict=dates(body)
  rs=a or start;re_=b or end
  if re_ and re_<today:continue
  if re_==today and clock and now.strftime('%H:%M')>clock:continue
  if b and end and b!=end:result['checks'].append('Kaynak ve metin son tarihi farklı');conflict=True
  if a and start and a!=start:result['checks'].append('Başlangıç tarihi çelişkili');conflict=True
  if not b:result['checks'].append('Son başvuru tarihi doğrulanamadı')
  if not a:result['checks'].append('Başlangıç tarihi doğrulanamadı')
  if conflict:result['checks'].append('Başvuru tarihleri çelişkili')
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
  results.append(dict(result,clock=clock,title=title[:150]+' · '+result['role']+(' ('+code+')' if code else ''),url=url,city=city,district=district,sourceCity=sourcecity,start=rs,end=re_,source=name,id=uid,quota=quota if quota.isdigit() else '',apply=apply,version=3,verifiedDates=bool(a and b and not conflict),seen=today))
 return results,True,miss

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
 path=Path('docs/data.js')
 try:old=json.loads(path.read_text().split('=',1)[1].rstrip(';'))['rows']
 except Exception:old=[]
 # Recover initial recent publications; subsequent runs only need a rolling week.
 days=14 if not any(x.get('version')==3 for x in old) else 7
 for i in range(days):
  day=now-timedelta(days=i)
  sources['Resmî Gazete '+day.strftime('%d.%m')]=day.strftime('https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/%Y/%m/%Y%m%d-4.htm')
 status={};items={};read_count=0
 with ThreadPoolExecutor(4) as pool:
  for name,st,found in pool.map(discover,sources.items()):
   status[name]=st;print(name,st,flush=True)
   for title,url,city,start,end in found:
    if ok(url) and not re.search(NONJOB,norm(title)) and not re.search(r'merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu',norm(title)) and (not end or end>=today):
     uid=identity(url)
     if uid not in items:items[uid]=(title,url,city,start,end,name)
 # Never carry previous-version matches forward. Keep recent v3 entries only if still potentially live.
 rows={x['id']:x for x in old if x.get('version')==3 and x.get('seen','')>=recent and (x.get('end','')>=today or not x.get('end') and x.get('seen','')>=today)}
 print('İncelenecek benzersiz bağlantı:',len(items),flush=True)
 with ThreadPoolExecutor(5) as pool:
  for item,(newrows,readable,miss) in zip(items.values(),pool.map(inspect,items.values())):
   status[item[-1]]['miss']+=int(not readable)+miss
   read_count+=int(readable)
   if readable:
    rows={k:v for k,v in rows.items() if v['url']!=item[1]}
   for row in newrows:rows[row['id']]=row
 # A new scan with partial sources must never market missing data as no jobs.
 data=dict(version=3,updated=datetime.now(ZoneInfo('Europe/Istanbul')).strftime('%d.%m.%Y %H:%M'),sources=status,rows=list(rows.values()),inspected=len(items),readable=read_count)
 path.write_text('window.DATA='+json.dumps(data,ensure_ascii=False))
 print('Kayıt:',len(rows),'Kaynak uyarısı:',sum(bool(v['error'] or v['miss']) for v in status.values()),flush=True)
if __name__=='__main__':main()

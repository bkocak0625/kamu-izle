import re,json,subprocess as sp,tempfile,os,hashlib,sys,threading
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urljoin,urlparse,quote,urlencode,urldefrag
from concurrent.futures import ThreadPoolExecutor
from lxml import html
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
   try:page.wait_for_load_state('networkidle',timeout=10000)
   except Exception:pass
   return doc(page.content().encode())
  finally:br.close()
def read(u,depth=0):
 b=get(u)
 if b.startswith(b'%PDF'):return pdf(b),0
 a=doc(b)
 if 'kariyerkapisi.gov.tr' in u and not re.search(RECRUIT,norm(txt(a))):a=render(u)
 for n in a.xpath('//script|//style|//header|//footer|//nav'):n.drop_tree()
 main=a.xpath('//main|//article')
 body=max(main,key=lambda n:len(txt(n))) if main else a
 s=txt(body);miss=0;seen=set()
 if not depth:
  for link in a.xpath('//a/@href|//iframe/@src'):
   v=urljoin(u,link)
   if '.pdf' not in v.lower() or not ok(v) or v in seen:continue
   if len(seen)>=8:
    miss+=1;break
   seen.add(v)
   try:part,_=read(v,1);s+='\n'+part
   except Exception:miss+=1
 if len(s)<100 or 'aradiginiz sayfa bulunamadi' in norm(s):raise ValueError('İlan metni okunamadı')
 return s,miss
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
def links(name,u,errors):
 # A blocked HTTP request is reported; no attempt to evade server access controls.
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
 elif name=='Kariyer Kapısı':
  a=render(u)
  rows=a.xpath('//*[@id="pnlIlanlar"]//*[contains(concat(" ",normalize-space(@class)," ")," row ")]')
  if not rows:raise ValueError('Aktif ilan listesi okunamadı')
  for l in rows:
   anchors=l.xpath('.//a[@href]')
   if not anchors:continue
   title=txt(l)
   if candidate_title(title):yield title,urljoin(u,anchors[0].get('href')),'','',''
  if a.xpath('//a[contains(@href,"Page") or contains(@href,"page=")]'):errors.append('sayfalama kontrolü')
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
 try:body,miss=read(url)
 except Exception:return None,False,0
 result=classify(title,body)
 if not result:return None,True,miss
 a,b,clock,conflict=dates(body)
 if b and end and b!=end:result['checks'].append('Kaynak listesi ve asıl metin son tarihi farklı')
 if a and start and a!=start:result['checks'].append('Başlangıç tarihi çelişkili')
 start=a or start;end=b or end
 # A list deadline alone is only a hint, not verified application date.
 if end and not b:result['checks'].append('Son tarih yalnızca kaynak listesinden')
 if conflict:result['checks'].append('Başvuru tarihleri çelişkili')
 if end and end<today:return None,True,miss
 pub=publication(title)
 if not end and pub and pub<recent:return None,True,miss
 if not end:
  # Only retain plausible recruitment notices for review, not navigation/old announcements.
  if not re.search(RECRUIT,norm(title+' '+body)):return None,True,miss
  if not pub and not name.startswith(('İŞKUR','Kariyer','Resmî Gazete')):return None,True,miss
  result['checks'].append('Son başvuru tarihi doğrulanamadı')
 if not start:result['checks'].append('Başlangıç tarihi doğrulanamadı')
 if miss:result['checks'].append('Bazı ilan ekleri okunamadı')
 # City tags from portals are discovery metadata, not proven workplace.
 city='';district=''
 loc=re.search(r'(?:görev yeri|görev yapılacak yer|çalışma yeri|istihdam yeri|görev yapılacak il|istihdam edileceği il|çalışılacak il|istihdam edilecek il)\s*[:\-]\s*([A-Za-zÇĞİÖŞÜçğıöşü]+)(?:\s*[/\-]\s*([A-Za-zÇĞİÖŞÜçğıöşü]+))?',body,re.I)
 provinces=json.loads(Path('provinces.json').read_text())
 if loc and norm(loc[1]) in {norm(p) for p in provinces}:
  city=next(p for p in provinces if norm(p)==norm(loc[1]));district=loc[2] or ''
 if not city:
  # Explicit municipal vacancy wording, not an employer HQ or exam location.
  municipal=re.search(r'([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+ili\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+belediye başkanlığı\s+bünyesinde.{0,100}istihdam',body,re.I)
  if municipal and norm(municipal[1]) in {norm(p) for p in provinces}:
   city=next(p for p in provinces if norm(p)==norm(municipal[1]));district=municipal[2]
   result['checks'].append('Belediye görev birimini doğrula')
 if not city:result['checks'].append('Görev yeri doğrulanmalı')
 if name=='İŞKUR işçi':result['status']='İşçi / şirket'
 # Preserve what is actually explicit, not all vacancy numbers in multi-job notices.
 cont=re.search(r'acik is sayisi\s*[:\-]?\s*(\d+)',norm(body))
 quota=cont[1] if cont else ''
 apply=''
 for m in re.finditer(r'https?://[^\s<>()"\']+',body):
  v=m[0].rstrip('.,;')
  if ok(v) and ('kariyerkapisi.gov.tr' in v or 'turkiye.gov.tr' in v):
   apply=v;break
 return dict(result,clock=clock,title=title[:220],url=url,city=city,district=district,sourceCity=sourcecity,start=start,end=end,source=name,id=identity(url),quota=quota,apply=apply,version=2,verifiedDates=bool(a and b and not conflict),seen=today),True,miss

def discover(pair):
 name,u=pair;errors=[];found=[]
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
 days=14 if not any(x.get('version')==2 for x in old) else 7
 for i in range(days):
  day=now-timedelta(days=i)
  sources['Resmî Gazete '+day.strftime('%d.%m')]=day.strftime('https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/%Y/%m/%Y%m%d-4.htm')
 status={};items={}
 with ThreadPoolExecutor(4) as pool:
  for name,st,found in pool.map(discover,sources.items()):
   status[name]=st;print(name,st,flush=True)
   for title,url,city,start,end in found:
    if ok(url) and not re.search(SKIP+'|'+NONJOB,norm(title)) and (not end or end>=today):
     uid=identity(url)
     if uid not in items:items[uid]=(title,url,city,start,end,name)
 # Never carry v1 false positives forward. Keep recent v2 entries only if still potentially live.
 rows={x['id']:x for x in old if x.get('version')==2 and x.get('seen','')>=recent and (x.get('end','')>=today or not x.get('end') and x.get('seen','')>=today)}
 print('İncelenecek benzersiz bağlantı:',len(items),flush=True)
 with ThreadPoolExecutor(5) as pool:
  for item,(row,readable,miss) in zip(items.values(),pool.map(inspect,items.values())):
   status[item[-1]]['miss']+=int(not readable)+miss
   if not row and readable:rows.pop(identity(item[1]),None)
   if row:rows[row['id']]=row
 # A new scan with partial sources must never market missing data as no jobs.
 data=dict(version=2,updated=datetime.now(ZoneInfo('Europe/Istanbul')).strftime('%d.%m.%Y %H:%M'),sources=status,rows=list(rows.values()))
 path.write_text('window.DATA='+json.dumps(data,ensure_ascii=False))
 print('Kayıt:',len(rows),'Kaynak uyarısı:',sum(bool(v['error'] or v['miss']) for v in status.values()),flush=True)
if __name__=='__main__':main()

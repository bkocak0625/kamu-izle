import re, json, subprocess as sp, tempfile, os, time, hashlib, unicodedata
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urljoin,urlparse,quote,urlencode
from concurrent.futures import ThreadPoolExecutor
from lxml import html
now=datetime.now(ZoneInfo('Europe/Istanbul'))
today=now.date().isoformat()
def norm(s):
 return re.sub(r'\s+',' ',unicodedata.normalize('NFKD',s.lower().replace('ı','i')).encode('ascii','ignore').decode()).strip()
def ok(u):
 h=urlparse(u)
 return h.scheme=='https' and (h.hostname or '').endswith(('.gov.tr','.bel.tr','.edu.tr'))
def get(u):
 if not ok(u):raise ValueError()
 return sp.check_output(['curl','--proto','=https','-fsSL','--max-time','19','--max-filesize','20000000','-e',urljoin(u,'/'),quote(u,safe=':/?=&%+;,@')],stderr=sp.DEVNULL)
def doc(b):
 try:return html.fromstring(b.decode('utf-8-sig'))
 except UnicodeDecodeError:return html.fromstring(b.decode('cp1254','replace'))
def txt(a):return ' '.join(' '.join(a.itertext()).split())
def pdf(b):
 with tempfile.TemporaryDirectory() as d:
  f=Path(d)/'in.pdf';f.write_bytes(b)
  t=sp.check_output(['pdftotext','-layout',str(f),'-'],timeout=25,stderr=sp.DEVNULL).decode(errors='replace')
  if len(t.strip())<100:
   sp.run(['pdftoppm','-l','4','-scale-to','1550','-gray',str(f),d+'/p'],timeout=35,check=True,stderr=sp.DEVNULL)
   for img in sorted(Path(d).glob('*.pgm')):
    t+=sp.check_output(['tesseract',str(img),'stdout','-l','tur+eng'],timeout=35,stderr=sp.DEVNULL).decode()
  return t
def read(u,depth=0):
 b=get(u)
 if b.startswith(b'%PDF'):return pdf(b)
 a=doc(b)
 for n in a.xpath('//script|//style|//header|//footer|//nav'):n.drop_tree()
 s=txt(a)
 if not depth:
  for link in a.xpath('//a/@href|//iframe/@src') :
   v=urljoin(u,link)
   if '.pdf' in v.lower() and ok(v):
    try:s+='\n'+read(v,1);break
    except Exception:pass
 if 'kariyerkapisi.gov.tr/ilandetay' in u.lower() and len(s)<300:
  from playwright.sync_api import sync_playwright
  with sync_playwright() as pw:
   br=pw.chromium.launch(executable_path=os.getenv('CHROME') or None)
   page=br.new_page();page.goto(u,wait_until='domcontentloaded');page.wait_for_timeout(3000)
   s=page.locator('body').inner_text()
   for link in page.locator('a,iframe').evaluate_all('els=>els.map(e=>e.href||e.src||"")'):
    if ok(link) and '.pdf' in link.lower():
     s+=' '+read(link,1);break
   br.close()
 if len(s)<125 or 'aradiginiz sayfa bulunamadi' in norm(s):raise ValueError()
 return s
def date(s):
 m=re.search(r'(\d{1,2})[./-](\d{1,2})[./-](20\d\d)',s)
 if m:
  try:return datetime.strptime('-'.join(m.groups()),'%d-%m-%Y').date().isoformat()
  except ValueError:pass
 return ''
def range_sbb(t):
 months='ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik'.split()
 ds=[]
 for day,mo in re.findall(r'(\d{1,2}) +([a-z]+)',norm(t)):
  if mo in months:
   n=months.index(mo)+1
   y=now.year+int(n<now.month-6)-int(n>now.month+6)
   ds.append(date(f'{day}.{n}.{y}'))
 return (ds[-2:] if len(ds)>=2 else ['',''])
skip=r'\bsydv\b|sosyal yardimlasma|zabita|itfaiye|infaz ve koruma|infaz koruma|komiser|ogretim (uyesi|elemani|gorevlisi)|arastirma gorevlisi|mufettis|bilisim personeli|uzman yardimci|subay|merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu'
role=r'psikolojik danis|rehberlik ve psikolojik|\bpdr\b|rehber ogretmen|buro (?:personel|memur|gorev|isc|eleman)|veri hazirlama|bilgisayar isletmen|zabit katib|zabit katip|idari (?:personel|gorev)|\bmemur\b|ofis (?:personel|eleman)'
def classify(title,body):
 t=norm(title);s=norm(body)
 if re.search(skip,t) or re.search('sosyal yardimlasma ve dayanisma vakfi|merkezi yerlestirme|kpss[- ]?20\\d\\d/\\d',s):return
 if re.search(r'zabita memuru|itfaiye eri|infaz ve koruma',s) and not re.search(role.split(r'|\bmemur')[0],s):return
 m=re.search(role,s+' '+t)
 if not m or not body:return
 if not re.search(r'psikolojik danis|\bpdr\b|rehber ogretmen|buro|ofis|veri hazirlama|bilgisayar isletmen|zabit kat|idari personel|herhangi bir lisans|\bmemur\b',t+' '+s):return
 if 'psikoloji lisans' in s and not re.search('psikolojik danis|pdr|herhangi bir lisans',s):return
 pdr=re.search(r'psikolojik danis|\bpdr\b|rehber ogretmen',s+' '+t)
 general=re.search(r'herhangi bir (?:dort yillik |4 yillik )?lisans|lisans (?:bolum|program)larindan herhangi|bolum ayrimi olmaksizin|en az lisans mezunu',s)
 reasons=[]
 if not (pdr or general):reasons.append('Bölüm uygunluğunu doğrula')

 for pat,msg in [(r'ehliyet|surucu belgesi','Ehliyet'),(r'sertifika|bilgisayar dersi','Sertifika / ders'),(r'\byds\b|yokdil|\bales\b','Dil / ALES'),(r'ikamet','İkamet süresi'),(r'deneyim|tecrube','Deneyim süresi'),(r'yasini|dogum tarihi','Yaş sınırı'),(r'formasyon','Formasyon'),(r'boy ve kilo|boyunda','Fiziksel şart')]:
  if re.search(pat,s):reasons.append(msg)
 pts=list(set(re.findall(r'\bp\s*3\b.{0,55}?(?:en az|asgari|taban)\s*(\d{2}(?:[.,]\d+)?)',s)))
 if re.search(r'kpss (?:puani |sarti )?aranma',s):score='KPSS aranmadığı belirtilmiş'
 elif pts:score='P3 · '+', '.join(sorted(pts))
 else:score='KPSS şartını kontrol et'
 if 'aranmadığı' not in score and (not re.search(r'2026.{0,85}kpss|kpss.{0,45}2026',s) or len(pts)!=1):reasons.append('Sınav yılı / puan türü')
 if not (pdr or general) and re.search('programlarinin birinden mezun|bolumlerinden birinden mezun|programindan mezun',s):return
 if 'tercihen' not in s and s.count('mezun olmak')<=1 and re.search(r'(?:surucu belgesine|ehliyete|bilgisayar isletmeni sertifikasina) sahip olmak|(?:yds|ales).{0,35}en az \d+',s):return
 if 'kpss' in s and '2026' not in s and re.search('202[45].{0,25}kpss',s) and not re.search('aranma',s):return
 if re.search(r'(?:en az )?b sinifi surucu belgesine sahip olmak|b sinifi ehliyet sahibi olmak',s) and s.count('mezun olmak')==1 and 'tercihen' not in s:return
 limits={}
 for code,val in re.findall(r'\bp\s*([123])\b.{0,45}?(?:en az|asgari|taban)\s*(\d{2}(?:[.,]\d+)?)',s):
  limits[code]=min(float(val.replace(',','.')),limits.get(code,101))
 age=re.search(r'(\d{2}) yasini doldurmamis',s)
 return dict(status='İşçi / şirket' if re.search(r'kurum disi kamu isci|isci alim|surekli isci|gecici isci',s+' '+t) else 'Sözleşmeli' if re.search('sozlesmeli personel|4/b',s+' '+t) else 'Statüyü kontrol et',ageMax=int(age[1]) if age else None,limits=limits,kind='PDR' if pdr else 'İdari',score=score,checks=reasons,excerpt=re.sub(r'\b\d{7,}\b|\S+@\S+','…',s[max(0,m.start()-45):m.end()+185]) if body else '')
def links(name,u):
 a=doc(get(u))
 if name=='SBB':
  for l in a.xpath('//*[@id="nav2"]//a[@href]'):
   title=txt(l);start,end=range_sbb(title)
   if not re.search(skip,norm(title)) and re.search(r'memur|personel|isci|gorevli|isletmen|katip|katib',norm(title)):
    yield title,urljoin(u,l.get('href')),'',start,end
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
    title=txt(l.xpath('./td')[1])+' · '+txt(l.xpath('./td')[0]).split('(')[0].strip()
    yield title,urljoin(v,l.get('data-file-url')),city,'',date(txt(l))
 elif name=='Kariyer Kapısı':
  from playwright.sync_api import sync_playwright
  with sync_playwright() as pw:
   br=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
   page=br.new_page();page.goto(u,wait_until='domcontentloaded')
   page.wait_for_selector('#pnlIlanlar .row a',timeout=25000)
   for row in page.locator('#pnlIlanlar .row').all():
    title=row.inner_text().replace('\n',' ')
    if re.search('personel|memur|katip|katib|danisman|isletmen|gorevli',norm(title)):
     yield title,row.locator('a').first.evaluate('a=>a.href'),'','',date(title)
   br.close()
 else:
  for l in a.xpath('//a[@href]'):
   title=txt(l);s=norm(title)
   if re.search('personel|memur|isci al|istihdam|psikolojik danis|katip|katib|isletmen|basvuru ilani',s) and not re.search('sonuc|yedek|kazanan|teslim|mulakat tarih|goreve basla',s):
    yield title,urljoin(u,l.get('href')),'','',''
def inspect(item):
 title,url,city,start,end,name=item
 try:body=read(url)
 except Exception:body=''
 result=classify(title,body)
 if not result:return None,bool(body)
 if not end:
  match=re.search(r'(?:son basvuru|bitis tarihi)[^\d]{0,32}(\d{1,2}[./-]\d{1,2}[./-]20\d\d)',norm(body))
  if match:end=date(match[1])

 if end and end<today:return None,True
 if not end:result['checks'].append('Son tarih belirsiz')
 if not city:
  loc=re.search(r'(?:görev yeri|çalışma yeri|çalışma adresi)\s*[:\-]?\s*(Ankara|Antalya|Eskişehir)\b',body,re.I)
  if loc:city=loc[1].title()
 clock=re.search(r'\d{1,2}[./-]\d{1,2}[./-]20\d\d\s+(\d{1,2}:\d\d)',title)
 return dict(result,clock=clock[1].zfill(5) if clock else '',title=title[:210],url=url,city=city,start=start,end=end,source=name,id=hashlib.sha256(url.encode()).hexdigest()[:18]),bool(body)
if __name__=='__main__':
 sources=json.loads(Path('sources.json').read_text())
 for day in [now,now-timedelta(days=1)]:
  sources['Resmî Gazete '+day.strftime('%d.%m')]=day.strftime('https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/%Y/%m/%Y%m%d-4.htm')
 status={};items={};errors=[]
 for name,u in sources.items():
  errors=[]
  try:
   count=0
   for title,url,city,start,end in links(name,u):
    count+=1
    if ok(url) and not re.search(skip,norm(title)) and (not end or end>=today):items[url]=(title,url,city,start,end,name)
   status[name]=dict(url=u,count=count,error=('Eksik il sayısı '+str(len(errors)) if errors else '' if count else 'Liste doğrulanamadı'),miss=0)
  except Exception as e:status[name]=dict(url=u,count=0,error='Erişilemedi',miss=0)
  print(name,status[name],flush=True)
 path=Path('docs/data.js')
 old=json.loads(path.read_text().split('=',1)[1])['rows'] if path.exists() else []
 rows={x['id']:x for x in old if x['seen']>=(now-timedelta(days=65)).date().isoformat()}
 with ThreadPoolExecutor(3) as pool:
  for item,(x,readable) in zip(items.values(),pool.map(inspect,items.values())):
   if not readable:status[item[-1]]['miss']+=1
   if not x and readable:rows.pop(hashlib.sha256(item[1].encode()).hexdigest()[:18],None)
   if x:
    x['seen']=today
    rows[x['id']]=x
 data=dict(updated=now.strftime('%d.%m.%Y %H:%M'),sources=status,rows=list(rows.values()))
 path.write_text('window.DATA='+json.dumps(data,ensure_ascii=False))

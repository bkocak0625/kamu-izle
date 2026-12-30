"""Position-level extraction. Unknown criteria are not accepted as verified."""
import re
from decimal import Decimal
from rules import norm, PDR, GENERAL, SKIP, NONJOB, RECRUIT
ROLE=r'alan uzmani|uzman yardimcisi|uzman|danisman|sosyal hizmet personeli|egitim personeli|buro ve saha destek iscisi|egitmen|koordinator|rehberlik uzmani|destek personeli \(buro gorevlisi\)|destek personeli \(buro personeli\)|aile sosyal destek personeli|sosyal calismaci|sosyal hizmet uzmani|psikolojik danisman(?:lik)?|rehber ogretmen|psikolog|yurt yonetim personeli|buro personeli|buro memuru|buro elemani|buro gorevlisi|buro iscisi|veri hazirlama ve kontrol isletmeni|vhki|bilgisayar isletmeni|zabit kati[bp]i|idari personel|idari gorevli|ofis personeli|ofis elemani|sekreter|(?:ambar |vezne |tahsilat )?memur'
OTHER=r'(?:zabita|itfaiye|infaz ve koruma|uzman(?: yardimcisi)?|muhendis|tekniker|teknisyen|hemsire|doktor|akademik personel|ogretim uyesi|arastirma gorevlisi|profesor|docent|guvenlik gorevlisi|destek personeli|sofor|asci|temizlik personeli)'
ROLEFULL=re.compile(r'^(?:'+ROLE+r')(?:\s*\([^)]*\))*(?:\s+(?:kadin|erkek|kadin/erkek|erkek/kadin))?$')
DEGREE=r'(?:mezun|diploma|lisans|universite|yuksekogretim|\b(?:4001|4133)\b)'
GENERAL2=GENERAL+r'|lisans mezunu olmak|dort yillik (?:universite|yuksekogretim|fakulte) mezunu olmak'
EXTRA=[(r'ehliyet|surucu belgesi','Ehliyet'),(r'sertifika|bilgisayar dersi','Sertifika / ders'),(r'\byds\b|yokdil|\bales\b','Dil / ALES'),(r'ikamet','İkamet süresi'),(r'deneyim|tecrube','Deneyim süresi'),(r'yasini|dogum tarihi|dogumlu olmak','Yaş sınırı'),(r'formasyon','Formasyon'),(r'boy ve kilo|boyunda','Fiziksel şart'),(r'yazili sinav|sozlu sinav|mulakat|uygulamali sinav','Kurum sınavı / mülakat'),(r'yuksek lisans|doktora','Lisansüstü eğitim'),(r'\bkadin\b|\berkek\b','Cinsiyet şartı'),(r'orgun egitim|aktif kaydi','Öğrencilik şartı')]
def role_name(value):
 s=norm(value).strip(' :-')
 return s if ROLEFULL.fullmatch(s) else ''
def degree_kind(criteria):
 s=norm(criteria)
 # A numeric code is accepted only in a qualification cell/clause, never a job ID.
 if re.search(r'\b(?:4133|4001)\b.{0,20}(?:haric|disinda|olmamak)',s):return ''
 if re.search(r'\b4133\b',s):return 'PDR'
 # PDR must occur in the degree requirement itself, not a task description.
 criteria=re.sub(r'(?i)\bp\s*\.\s*d\s*\.\s*r\b\.?', 'PDR',criteria)
 for clause in re.split(r'[;•]|\.(?=\s+[a-z])',re.sub(r'\s*\n\s*',' ',criteria)):
  n=norm(clause)
  n=re.sub(r'\bp[ .-]+d[ .-]+r\b','pdr',n)
  n=re.sub(r'\s*[/&]\s*',' ve ',n)
  if re.search(r'(?:pdr|rehberlik|danisma(?:nlik)?|mezunu?)\s+(?:haric|disinda|olmayan|olmamak)\b',n):continue
  if re.search(r'psikolojik danisma(?:nlik)? ve rehberlik|rehberlik ve psikolojik danisma(?:nlik)?|\bpdr\b|egitimde psikolojik hizmetler|rehberlik ve psikolojik danisma\b',n) and re.search(r'mezun|lisans program|lisans bolum',n) and not re.search(r'\byuksek lisans\b|\bdoktora\b|(?:pdr|rehberlik|danismanlik)\s+haric',n):
   return 'PDR'
 # Exclude associate/high-school requirements before broad patterns.
 if re.search(r'\bon\s*lisans\b|ortaogretim|\blise\b',s) and not re.search(GENERAL,s):return ''
 broad=re.search(r'(?:universitelerin|yuksekogretim kurumlarinin) (?:en az )?(?:4|dort) yillik (?:lisans )?(?:bolum|program)l(?:ar|er)inin herhangi birinden mezun',s)
 unrestricted=re.search(r'\b(?:herhangi bir (?:alanda|bolumde|programda) lisans|(?:(?:^|;\s*)(?:universitelerin )?lisans (?:programlarinin|bolumlerinin)|(?:dort|4) yillik (?:fakultelerin|yuksekokullarin)) herhangi birinden|(?:bolum|program|alan) (?:sarti aranmaksizin|ayrimi yapilmaksizin) (?:en az )?lisans)\s+mezun',s)
 if unrestricted and re.search(r'(?:fakultesi|iktisat|muhendislik|isletme|hukuk|egitim bilimleri).{0,70}lisans programlarinin',s):return ''
 if broad or unrestricted or re.search(GENERAL,s):
  if re.search(r'herhangi bir lisans(?: programindan)? (?:mezunu |mezun )?(?:olmamak|olmayan)|lisans mezuniyeti bulunmamak|\bon\s*lisans programlarindan herhangi',s):return ''
  if re.search(r'en az ortaogretim|en az lise|en az on lisans',s):return ''
  if not broad and not unrestricted and re.search(r'(?:fakultelerinin|fakultesinin|bolumlerinin|programlarinin)\s+herhangi',s):return ''
  return 'İdari'
 # Generic bare "lisans mezunu" only when it is an entire qualification clause.
 if any(re.fullmatch(r'(?:en az )?(?:(?:dort|4) yillik )?(?:lisans|universite|fakulte|yuksekogretim) mezunu (?:olmak|olmasi)',norm(c).strip(' .-')) for c in re.split(r'[;\n•]',criteria)):return 'İdari'
 return ''
def score_info(s,common='',exam_year='2026'):
 n=norm(s); c=norm(common)
 n=re.sub(r'kpss(?=p[123]\b)','kpss ',n)
 pairs=set()
 for pat in [r'\b(?:kpss\s*[/()]?\s*)?p\s*([123])\b\s*\)?\s*(?:\(|[:/-])?\s*(?:(?:puan turunden|puanindan|puani|puan turu)\s*)?(?:(?:en az|asgari|taban)\s*)?(\d{2,3}(?:[.,]\d+)?)\b',r'\bp\s*([123])\b.{0,45}?(?:en az|asgari|taban)\s*(\d{2,3}(?:[.,]\d+)?)']:
  for k,v in re.findall(pat,n):
   if Decimal(v.replace(',','.'))<=100:pairs.add((k,v.replace(',','.')))
 years=set(re.findall(r'\b(20\d{2})\b(?: yili| yilinda)?\s*(?:kpss|kamu personeli secme)',n))
 years.update(re.findall(r'kpss\s*\(?[bB]?\)?\s*(?:sinavi\s*)?(20\d{2})\b',n))
 for first,last in re.findall(r'\b(20\d\d)\s*(?:veya|ve|/|-)\s*(20\d\d)(?: yili| yillarinda| yillarina ait)?\s*(?:kpss|kamu personeli secme)',n):years.update((first,last))
 if not years:years=set(re.findall(r'\b(20\d{2})\b(?: yili| yilinda)?\s*(?:kpss|kamu personeli secme)',c))
 if not years and re.search(r'\b(?:kpss|p[123])\b',n):
  years.update(re.findall(r'\b(20\d\d) yili(?:nda)? yapilan (?:kamu personeli secme|kpss)',c))
 no=bool(re.search(r'kpss(?:\s+puan[i]?|\s+sarti)?\s+(?:aranma[zy]|istenme[zy]|zorunlu degil)',n))
 if exam_year and years and exam_year not in years and not no:return None
 if no and not pairs:return ('KPSS aranmıyor',{},[])
 if not pairs:
  types=set(re.findall(r'\bp\s*([123])\b',n))
  vals=set(re.findall(r'(?:en az|asgari|taban)\s*(\d{2,3}(?:[.,]\d+)?)\s*(?:puan|\))',n))
  vals.update(re.findall(r'(?:en az|asgari|taban)\s*[a-z ]{3,25}\s*\((\d{2,3}(?:[.,]\d+)?)\)\s*puan',n))
  if len(types)==1 and len(vals)==1:
   v=next(iter(vals)).replace(',','.')
   if Decimal(v)<=100:pairs.add((next(iter(types)),v))
 if not pairs and re.search(r'\bp\s*(?:93|94)\b',n) and not re.search(r'\bp\s*[123]\b',n):return None
 if not pairs and not re.search(r'\bp\s*\d+\b|kpss',n):
  pc=re.sub(r'kpss(?=p[123]\b)','kpss ',c)
  kinds=set(re.findall(r'\bp\s*(\d{1,3})\b',pc))
  if len(kinds)==1 and kinds.issubset({'1','2','3'}) and re.search(r'(?:tum (?:kadrolar|adaylar|pozisyonlar) icin|butun adaylar icin).{0,120}kpss',pc):
   pairs.update((k,v.replace(',','.')) for k,v in re.findall(r'\bp\s*([123])\b.{0,36}?(?:en az|asgari|taban)\s*(\d{2,3}(?:[.,]\d+)?)\s*(?:puan|\()',pc) if Decimal(v.replace(',','.'))<=100)
 if not pairs:return ('KPSS şartı belirsiz',{},['KPSS yılı / türü / eşik doğrulanmalı'])
 score=', '.join('P'+k+' ≥ '+v.replace('.',',') for k,v in sorted(pairs))
 if years:score+=' · '+ '/'.join(sorted(years))
 limits={k:float(v) for k,v in pairs} if len(pairs)==1 and (not exam_year or exam_year in years) else {}
 return score,limits,([] if limits else ['KPSS yılı / alternatif puan şartı doğrulanmalı'])
def classify_position(role,criteria,common='',exam_year='2026',generalized=False):
 r=role_name(role); kind=degree_kind(criteria)
 if not kind:return None
 if not r:
  # PDR admission or the explicit 4001 code can appear under non-standard titles.
  if not generalized or not re.search(r'[a-z]',norm(role)) or len(role)>100:return None
  r=norm(role)
 if kind=='İdari' and not generalized and re.search(r'egitmen|koordinator|rehberlik uzmani|psikolog|psikolojik danisman|rehber ogretmen|aile sosyal destek personeli|sosyal calismaci|sosyal hizmet uzmani',r):return None
 # PDR degree may qualify for a listed administrative role as well.
 info=score_info(criteria,common,exam_year)
 if info is None:
  if not generalized:return None
  info=('KPSS şartı ilan metninden kontrol edilmeli',{},['KPSS türünü asıl ilandan kontrol et'])
 score,limits,checks=info; n=norm(criteria)
 for pat,label in EXTRA:
  if re.search(pat,n):checks.append(label)
 required=[]
 for pat,k in [(r'(?:surucu belgesine|ehliyete|surucu belgesi|ehliyeti)\s+sahip olmak','license'),(r'(?:bilgisayar isletmenligi|bilgisayar isletmeni|bilgisayar kullanim[i]?) sertifikasina sahip olmak','computerCertificate'),(r'\byds\b.{0,60}en az \d+','languageScore'),(r'\bales\b.{0,40}en az \d+','ales')]:
  if re.search(pat,n) and not re.search(r'tercihen|veya|alternatif',n):required.append(k)
 status='İşçi / şirket' if re.search(r'kurum disi kamu isci|isci alim|surekli isci|gecici isci',norm(common+' '+criteria)) else '4/B' if re.search(r'4\s*/\s*b|4. maddesinin \(?b',norm(common)) else 'Sözleşmeli' if 'sozlesmeli' in norm(common) else 'Statüyü kontrol et'
 return dict(role=role.strip(),kind=kind,kinds=[kind],degree='PDR kabul ediliyor' if kind=='PDR' else 'Herhangi bir lisans',score=score,limits=limits,required=required,checks=checks,status=status,ageMax=None,excerpt=criteria[:350])
def header_map(row):
 m={}
 for i,c in enumerate(row):
  n=norm(c)
  if re.search(r'(?:pozisyon|unvan|kadro|ilan) kodu',n):m['code']=i
  elif re.search(r'\bunvan[i]?\b|pozisyon adi|meslek adi|kadro adi|^pozisyon$|^meslek$|^gorev adi$',n):m['role']=i
  elif re.search(r'ogrenim durumu|mezuniyet durumu|egitim durumu|ogrenim dali',n):m['degree']=i
  elif re.search(r'nitelik kod',n):m.setdefault('codes',[]).append(i)
  elif re.search(r'aranan|aranilan|nitelik(?:ler|leri|igi)?|ozel sart|mezuniyet sart|basvuru sart',n):m['criteria']=i
  elif re.search(r'\badet\b|kontenjan|kadro sayisi|pozisyon sayisi|adedi',n):m['quota']=i
  elif re.search(r'\bkod[u]?\b|ilan no|sira no|basvuru no|basvuru kodu',n):m['code']=i
  elif re.search(r'cinsiyet',n):m['gender']=i
  elif re.search(r'gorev yeri|istihdam yeri|calisma yeri|gorev yapilacak (?:il|yer)|^il(?:\s*/\s*ilce)?$|^ilce$|calisma adresi|atanacagi il|gorev ili|istihdam edilecegi il|^il adi$',n):m['loc']=i
  elif re.search(r'kpss|taban puan|puan turu',n):m.setdefault('score',[]).append(i)
 return m
def central_notice(title,body):
 # A condition forbidding earlier centralized placement is common in
 # individual recruitments; it is not itself a central placement notice.
 pattern=r'merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu'
 if re.search(pattern,norm(title)):return True
 if re.search(r'osym tarafindan (?:merkezi )?yerlestirme (?:yapilacaktir|yapilacak|gerceklestirilecektir)',norm(body[:2000])):return True
 for line in body.splitlines()[:6]:
  n=norm(line).strip()
  if len(n)<=180 and re.match(r'^(?:osym |kpss[- ]?20\d\d/\d |kamu personel secme sinavi )?(?:merkezi yerlestirme|tercih kilavuzu|kpss[- ]?20\d\d/\d)',n):
   return True
 return False

def candidates(title,body,tables,exam_year='2026',generalized=False):
 header=norm(title+' '+body[:600])
 if central_notice(title,body) or re.search(((r'sosyal yardimlasma|\bsydv\b|' if not generalized else '')+r'ogretim uyesi alim|ogretim elemani alim|akademik personel alim'),header) or re.search(NONJOB,norm(title)):return []
 results=[]; had_table=False
 for table in tables:
  h={}
  for row in table:
   row=[str(c or '').replace('\n',' ').strip() for c in row]
   proposed=header_map(row)
   if 'role' in proposed and ('criteria' in proposed or 'degree' in proposed or 'codes' in proposed):h=proposed;had_table=True;continue
   if not h:continue
   get=lambda k:row[h[k]] if k in h and h[k]<len(row) else ''
   role=get('role')
   if not role_name(role) and not generalized:continue
   # Never infer a degree code from a position number, quota or score.
   criteria=' ; '.join(v for v in [get('degree'),get('criteria')]+[row[i] for i in h.get('codes',[]) if i<len(row)] if v)
   if not re.search(DEGREE,norm(criteria)):continue
   criteria+=' ; '+' '.join(row[i] for i in h.get('score',[]) if i<len(row))+' ; '+get('gender')
   rec=classify_position(role,criteria,title+' '+body,exam_year,generalized)
   if rec:results.append((rec,get('code'),get('quota'),get('loc'),criteria))
 if had_table and (results or not generalized):return results
 # Each İŞKUR form owns its job title, quota and qualifications.
 forms=re.split(r'(?im)^\s*(?:[iIlL|_][ \t]+)?[^a-zA-Z\n]{0,4}Meslek\s+(?:Ad[ıiu]|Unvan[ıi])\s*[:\-]\s*',body)
 if len(forms)>1:
  for form in forms[1:]:
   first=form.splitlines()[0] if form else ''
   role=re.split(r'(?i)\s*(?:açık|acik|agik)\s+(?:iş|is)|\s{3,}|\|',first)[0].strip(' _-')
   if not role_name(role) and not generalized:continue
   qm=re.search(r'(?:acik|agik) is sayi(?:si)?\s*:?\s*(\d+)(?!\d)(?!\s+\d)',norm(form[:300]))
   qm=qm[1] if qm else ''
   # No contact information is included in a public excerpt.
   criteria=re.split(r'(?i)MÜRACAAT KOŞULLARI|ARANAN NİTELİKLER|BAŞVURU ŞARTLARI',form)[-1]
   criteria=re.split(r'(?i)BAŞVURU İÇİN GEREKLİ|İSTENİLEN BELGELER|İLETİŞİM',criteria)[0]
   if generalized:
    criteria=re.split(r'(?im)^\s*EK-1\s*$|^\s*MESLEK AD[Iİ]\s*:',criteria)[0]
   rec=classify_position(role,criteria,title,exam_year,generalized)
   if rec:
    rec['excerpt']=' '.join(line.strip() for line in criteria.splitlines() if re.search(r'mezun|lisans|kpss|sertifika|tecrube|ikamet',norm(line)))[:320]
    rec['checks'].append('İŞKUR formundaki çalışma yeri ve başvuru usulü')
    results.append((rec,'',qm,'',form))
  return results
 # Unstructured listing: find a positive role only as an explicit line/heading or title,
 # not from legal text/signatures. Read the adjacent qualifications, stop at other roles.
 lines=body.splitlines()
 heading=re.compile(r'^\s*(?:[\w.-]{1,16}\s*[-–:.)]\s*)?(?P<role>'+ROLE+r')(?:\s*\([^)]*\))?(?:\s*[:–-]\s*|\s+pozisyonu icin|\s{2,}|\s*$)',re.I)
 role_lead=re.compile(r'^(?:'+ROLE+r'|'+OTHER+r')\b')
 for i,line in enumerate(lines):
  # norm collapses spaces, so preserve the actual column boundary first.
  n=norm(re.sub(r'[ \t]{2,}', ' : ',line.strip(),count=1)); m=heading.match(n)
  if not m:continue
  role=m['role']; parts=[line]
  for l in lines[i+1:i+16]:
   if role_lead.match(re.sub(r'^\d+[).:-]\s*','',norm(l))) or re.search(r'^(?:genel sartlar|basvuru tarihleri|basvuru sekli|istenilen belgeler)',norm(l)):break
   parts.append(l)
  criteria=' ; '.join(parts)
  rec=classify_position(role,criteria,title+' '+body,exam_year,generalized)
  if rec:
   rec['checks'].append('Metin ayrıştırması: kadro satırını doğrula')
   results.append((rec,'','','',criteria))
 if not results:
  # A single-role short advert whose title begins with the actual role.
  t=norm(title)
  m=re.search(r'\b('+ROLE+r')\s+(?:alim|ilan|basvuru)',t) if generalized else re.match(r'^('+ROLE+r')\s+(?:alim|ilan|basvuru)',t)
  if m and not re.search(OTHER,norm(body[:1000])):
   rec=classify_position(m[1],body,title,exam_year,generalized)
   if rec:rec['checks'].append('Metin ayrıştırması: kadro şartlarını doğrula');results.append((rec,'','','',body))
 return results



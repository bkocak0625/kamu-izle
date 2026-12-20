"""Conservative filters: an unverified candidate is never a verified open job."""
import re
import unicodedata
from datetime import date as Date, timedelta

def norm(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', str(s).lower().replace('ı','i').replace('–','-').replace('—','-')).encode('ascii','ignore').decode()).strip()

MONTHS='ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik'.split()
D=r'(?:\d{1,2}[./-]\d{1,2}[./-]20\d{2}|\d{1,2}\s+(?:'+'|'.join(MONTHS)+r')\s+20\d{2}|20\d{2}-\d{2}-\d{2})'
def date(s):
    m=re.search(D,norm(s))
    if not m:return ''
    v=m.group()
    try:
        if re.match(r'20\d{2}-',v):return Date.fromisoformat(v).isoformat()
        if ' ' in v:
            day,month,year=v.split();return Date(int(year),MONTHS.index(month)+1,int(day)).isoformat()
        d,m,y=map(int,re.split(r'[./-]',v));return Date(y,m,d).isoformat()
    except ValueError:return ''

def publication(title):
    s=norm(title)
    m=re.match(D,s)
    return date(m.group()) if m else ''

def dates(body):
    s=norm(body); starts=[]; ends=[]; clocks=[]
    # Prefer a labelled application period, not announcement/exam/document delivery dates.
    for m in re.finditer(r'basvuru (?:tarihleri|tarihi|suresi|takvimi|donemi|araligi)|basvurular(?:i)?\b|muracaat tarihleri',s):
        chunk=s[m.end():m.end()+220]
        chunk=re.sub(r'\b(?:pazartesi|sali|carsamba|persembe|cuma|cumartesi|pazar) gunu\b','',chunk)
        chunk=re.sub(r' +',' ',chunk)
        cut=re.search(r'\b(?:sinav tarihi|mulakat tarihi|ilan tarihi|sonuc ilan|sinav yeri|belge teslim)\b',chunk)
        if cut:chunk=chunk[:cut.start()]
        pair=re.search('('+D+r')\s*(?:saat\s*)?(?:\d{1,2}[:.]\d{2}(?:[\x27]?(?:da|de|ta|te))?)?\s*(?:tarihinden|tarihleri|tarihinde|tarihleri arasinda|itibaren)?\s*(?:-|–|—|ile|ve|itibaren|baslayip|baslayarak|baslayacak(?: olup)?|tarihinden)\s*('+D+')',chunk)
        if not pair:
            short=re.search(r'\b(\d{1,2})\s*-\s*('+D+r')',chunk)
            if short:
                b=date(short[2])
                if b:
                    try:a=Date.fromisoformat(b).replace(day=int(short[1])).isoformat()
                    except ValueError:a=''
                    if a and a<=b:starts.append(a);ends.append(b)
        if pair:
            a,b=map(date,pair.groups())
            if a and b and a<=b:
                starts.append(a);ends.append(b)
                tail=chunk[pair.end():pair.end()+35]
                cm=re.match(r'\s*(?:tarihinde\s*)?(?:saat\s*)?\(?([0-2]?\d[:.]\d{2})',tail)
                if cm:clocks.append((b,cm[1].replace('.',':').zfill(5)))
        # One-day application with explicit times.
        one=re.match(r'\s*[:\-]?\s*('+D+r')\s*(?:/|,|saat)?\s*([0-2]?\d[:.]\d{2})\s*[-–]\s*([0-2]?\d[:.]\d{2})',chunk)
        if one:
            a=date(one[1]);starts.append(a);ends.append(a);clocks.append((a,one[3].replace('.',':').zfill(5)))
    for pattern, target in [(r'(?:ilk basvuru tarihi|basvuru (?:baslangic|baslayis)(?: (?:tarihi|tarih ve saati))?|baslangic tarihi)',starts),(r'(?:son basvuru (?:tarihi|tarih ve saati)|son basvuru|basvuru bitis(?: (?:tarihi|tarih ve saati))?|bitis tarihi|basvuru son tarihi|muracaat bitis tarihi)',ends)]:
        for m in re.finditer(pattern+r'[^0-9]{0,25}('+D+r')',s):
            d=date(m[1]);target.append(d)
            if target is ends:
                cm=re.match(r'\s*(?:tarihinde\s*)?(?:saat\s*)?\(?([0-2]?\d[:.]\d{2})',s[m.end():m.end()+35])
                if cm:clocks.append((d,cm[1].replace('.',':').zfill(5)))
    # Explicitly described opening and closing with times, e.g. university notices.
    for m in re.finditer(r'basvurular(?:i)?[^.]{0,35}?('+D+r')\s*(?:tarihinde|tarihinden)?\s*(?:saat\s*)?([0-2]?\d[:.]\d{2})(?:[^0-9]{0,70})('+D+r')\s*(?:tarihinde)?\s*(?:saat\s*)?([0-2]?\d[:.]\d{2})',s):
        a,b=date(m[1]),date(m[3])
        if a and b and a<=b:
            starts.append(a);ends.append(b);clocks.append((b,m[4].replace('.',':').zfill(5)))
    a,b=set(filter(None,starts)),set(filter(None,ends))
    conflict=len(a)>1 or len(b)>1
    start=next(iter(a)) if len(a)==1 else ''
    end=next(iter(b)) if len(b)==1 else ''
    if start and end and start>end:conflict=True;start=end=''
    hours={h for d,h in clocks if d==end and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',h)}
    return start,end,next(iter(hours)) if len(hours)==1 else '',conflict or len(hours)>1

SKIP=r'\bsydv\b|sosyal yardimlasma|zabita|itfaiye|infaz ve koruma|infaz koruma|komiser|ogretim (uyesi|elemani|gorevlisi)|arastirma gorevlisi|mufettis|bilisim personeli|uzman yardimci|subay|merkezi yerlestirme|kpss[- ]?20\d\d/\d|tercih kilavuzu'
NONJOB=r'yerlesen aday|yerlestirilen aday|yerlesmeye hak|tavan ve taban|taban ve tavan|taban puanlari|sinav sonuc|basvuru sonuc|degerlendirme sonuc|nihai sonuc|sonuc ilan|yedek aday|kazanan aday|istenilen belgeler|belge teslim|goreve basla|hizmet ici|memnuniyet anket|sube mudurlugu$|gorevde yukselme|unvan degisikligi|yer degistirme|ihale|kiyafet alimi|mal alimi|hizmet alimi|kura sonuc|mulakat tarih|sinav tarihleri|basvuru listesi'
PDR=r'psikolojik danis|rehberlik ve psikolojik|\bpdr\b|rehber ogretmen|egitimde psikolojik hizmetler'
OFFICE=r'buro (?:personel|memur|gorev|isc|eleman)|veri hazirlama|\bvhki\b|bilgisayar isletmen|zabit katib|zabit katip|idari (?:personel|gorev)|\bmemur\b|ofis (?:personel|eleman)|sekreter'
GENERAL=r'herhangi bir (?:dort yillik |4 yillik )?(?:lisans|fakulte|yuksekogretim)|lisans (?:bolum|program)larindan herhangi|bolum ayrimi olmaksizin|en az (?:dort yillik |4 yillik )?lisans mezunu|en az lisans duzeyinde mezun|\b4001\b|dort yillik yuksekogretim kurumlarinin herhangi'
RECRUIT=r'personel (?:alim|istihdam)|memur (?:alim|alimina)|isci alim|alim ilan|alimi yapil|istihdam edilmek uzere|ilk defa atanmak|ise alim|acik is sayisi|basvuru sartlari|basvuru tarihleri|sozlesmeli .{0,30} alim'
OTHER=r'\b(?:muhendis|mimar|tekniker|teknisyen|hemsire|doktor|ebe|psikolog|avukat|eczaci|veteriner|koruma ve guvenlik|sofor|asci|temizlik gorevlisi)\b'

def candidate_title(title):
    t=norm(title)
    return not re.search(SKIP+'|'+NONJOB,t) and bool(re.search(RECRUIT+'|'+PDR+'|'+OFFICE+r'|personel|istihdam|basvuru ilani|gorevli|katip|katib|isletmen|danisman',t))

def classify(title,body):
    t=norm(title);s=norm(body)
    if not s or re.search(SKIP+'|'+NONJOB,t):return
    if re.search(r'\bkpss[- ]?20\d\d/\d\b|osym araciligiyla.{0,80}tercih|sosyal yardimlasma ve dayanisma vakfi',s):return
    pdr=bool(re.search(PDR,s))
    general=bool(re.search(GENERAL,s))
    # A generic mention of civil servants in standard legal conditions is not a vacancy.
    office=bool(re.search(OFFICE.replace(r'|\bmemur\b',''),s+' '+t) or re.search(r'\bmemur\b',t) or re.search(r'(?:unvan|pozisyon|kadro|meslek adi)\s*[:\-]?\s*memur\b',s))
    if re.search(OTHER,t) and not pdr and not re.search(OFFICE.replace(r'|\bmemur\b',''),t):return
    if not(pdr or office):return
    if not re.search(RECRUIT,t+' '+s) and not (pdr or general):return
    if re.search(r'psikoloji (?:lisans|bolum)',s) and not (pdr or general):return
    if not (pdr or general):
        if re.search(r'\bon\s*lisans mezunu|ortaogretim mezunu|lise mezunu',s) and not re.search(r'\b(?:dort yillik|4 yillik|lisans)\b',re.sub(r'on\s*lisans','',s)):return
        # Do not treat a required named degree as any-degree office work.
        if re.search(r'(?:programlarinin|bolumlerinin) birinden mezun|programindan mezun|bolumunden mezun',s):return
    reasons=[]
    if not (pdr or general):reasons.append('Lisans / bölüm uygunluğu doğrulanmalı')
    if pdr and not re.search(PDR+r'.{0,95}(?:lisans|mezun)|(?:lisans|mezun).{0,95}(?:'+PDR+')',s):reasons.append('PDR mezuniyet şartı doğrulanmalı')
    multi=bool(pdr and office or re.search(r'pozisyon (?:dagilim|sayilari)|alt ilan|kadro (?:dagilim|tablosu)|unvanlar|pozisyonlar',s) or len(set(re.findall(OTHER,s)))>1)
    if multi:reasons.append('Kadro bazında mezuniyet, puan ve kontenjan kontrolü')
    for pat,msg in [(r'ehliyet|surucu belgesi','Ehliyet'),(r'sertifika|bilgisayar dersi','Sertifika / ders'),(r'\byds\b|yokdil|\bales\b','Dil / ALES'),(r'ikamet','İkamet süresi'),(r'deneyim|tecrube','Deneyim süresi'),(r'yasini|dogum tarihi','Yaş sınırı'),(r'formasyon','Formasyon'),(r'boy ve kilo|boyunda','Fiziksel şart'),(r'yazili sinav|sozlu sinav|mulakat|uygulamali sinav','Kurum sınavı / mülakat')]:
        if re.search(pat,s):reasons.append(msg)
    # Only explicit no-KPSS language counts. Never infer from missing score.
    nokpss=bool(re.search(r'kpss (?:puan[ıi]\s*|sart[ıi]\s*|sart[ıi] ve puan[ıi]\s*)?(?:aranmaz|aranmayacak|istenmez|istenmeyecek|zorunlu degil)',s))
    pairs=set()
    for code,val in re.findall(r'\b(?:kpss\s*)?p\s*([123])\b.{0,65}?(?:en az|asgari|taban)\s*(\d{2,3}(?:[.,]\d+)?)',s):
        if 0<=float(val.replace(',','.'))<=100:pairs.add((code,val.replace(',','.')))
    # Tabular P3 70 is a plausible threshold, but a multi-row table needs review.
    if re.search(r'kpss.{0,50}taban puan|taban puan.{0,50}kpss',s):
        for code,val in re.findall(r'\bp\s*([123])\s+(\d{2}(?:[.,]\d+)?)\b',s):
            if float(val.replace(',','.'))<=100:pairs.add((code,val.replace(',','.')))
    for val,code in re.findall(r'(?:en az|asgari)\s*(\d{2,3}(?:[.,]\d+)?).{0,35}?\bp\s*([123])\b',s):
        if 0<=float(val.replace(',','.'))<=100:pairs.add((code,val.replace(',','.')))
    years=set()
    for match in re.finditer(r'\bkpss\b',s):
        years.update(re.findall(r'\b20(?:2[0-9]|3[0-9])\b',s[max(0,match.start()-33):match.end()+25]))
    score='KPSS şartı belirsiz'
    limits={}
    if nokpss and not pairs and not multi:score='KPSS aranmıyor'
    elif pairs:
        score=', '.join('P'+c+' ≥ '+v.replace('.',',') for c,v in sorted(pairs))
        if years:score+=' · '+('/'.join(sorted(years)))
        if len(pairs)==1 and years=={'2026'} and not multi:
            c,v=next(iter(pairs));limits[c]=float(v)
        else:reasons.append('KPSS yılı, puan türü ve eşik kadroya göre kontrol edilmeli')
    else:reasons.append('KPSS şartı / yılı / puan türü doğrulanmalı')
    if years and '2026' not in years and not nokpss and not multi:return
    if not multi and 'tercihen' not in s and re.search(r'(?:surucu belgesine|ehliyete|bilgisayar isletmeni sertifikasina) sahip olmak|(?:yds|ales).{0,35}en az \d+',s):return
    kinds=(['PDR'] if pdr else [])+(['İdari'] if office and (general or not pdr) else [])
    # Evidence shown from role/degree context rather than header/legal boilerplate.
    m=re.search(PDR if pdr else OFFICE.replace(r'|\bmemur\b',''),s) or re.search(GENERAL,s) or re.search(r'\bmemur\b',s)
    excerpt=s[max(0,m.start()-50):m.end()+230] if m else s[:250]
    return dict(status='İşçi / şirket' if re.search(r'kurum disi kamu isci|isci alim|surekli isci|gecici isci',s+' '+t) else '4/B' if re.search(r'4\s*/\s*b|4. maddesinin b',s+' '+t) else 'Sözleşmeli' if 'sozlesmeli' in t else 'Statüyü kontrol et',ageMax=None,limits=limits,kind=kinds[0],kinds=kinds,score=score,checks=list(dict.fromkeys(reasons)),excerpt=re.sub(r'\b\d{7,}\b|\S+@\S+','…',excerpt),degree='PDR / ilgili lisans şartı' if pdr else 'Herhangi bir lisans' if general else 'Doğrulanmalı')


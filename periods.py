"""Application dates are extracted from labelled application text only."""
import re
from rules import D, MONTHS, date, norm, dates as legacy
from datetime import datetime

TIME=r'(?:[01]?\d|2[0-3])[:.]\d{2}(?![.\d])'
LABEL=r'(?:\bbasvuru(?:lar(?:i|in|inin|ini)?|nun)?\b|\bmuracaat(?:lar|i)?\b)'
END=r'(?:son basvuru(?: tarihi)?|basvuru (?:bitis|son) tarihi|basvuru bitis|muracaat bitis tarihi|son muracaat tarihi)'
START=r'(?:ilk basvuru tarihi|basvuru (?:baslangic|baslayis)(?: tarihi)?|basvurularin baslayacagi tarih)'
DAYS=r'\b(?:pazartesi|sali|carsamba|persembe|cuma|cumartesi|pazar)(?: gunu)?\b'
STOP=r'\b(?:yazili sinav|sozlu sinav|mulakat|kura cekim|sonuc aciklama|basvuru sonuc|sinav (?:yeri|tarihi)|ilan tarihi|evrak teslim|belge teslim|gorusme tarihi|mukerrer)\b'
def time_after(s):
 s=s.lstrip(', ')
 # Explicit dates followed by a dash and an HH:MM clock, as on official
 # university announcements. A date range after the dash is not a clock.
 if re.match(r'^-\s*(?:[01]?\d|2[0-3]):[0-5]\d(?![\d.])',s):s=s[1:].lstrip()
 s=re.sub(r'^\s*tarihleri arasinda\s*(?:son gun\s*)?(?=saat)', '',s)
 full=re.match(r'^\s*saat\s*:?\s*((?:[01]?\d|2[0-3])[:.]\d{2}[:.]\d{2})',s)
 if full:return full[1].replace('.',':').zfill(8)
 s=re.sub(r'^(\s*saat\s*:?\s*\d{1,2}[:.]\d{2})[:.]\d{2}\b',r'\1',s)
 m=re.match(r"\s*(?:tarih(?:i|inde|inden)?\s*)?[( ]*(?:saat(?:i)?\s*[:]?\s*)?[( ]*("+TIME+r")",s)
 return m[1].replace('.',':').zfill(5) if m else ''
# Enumerated consecutive days sharing a month/year (e.g. 21-22-23-24/12/2026).
# Expand the whole list before the ordinary range parser can mistake its last
# two days for the opening and closing dates.
DAY_LIST=re.compile(r'(?<![\d./-])(?P<days>\d{1,2}(?:\s*-\s*\d{1,2}){2,})(?:\s*[/.-]\s*|\s+)(?:(?P<month>\d{1,2})\s*[/.-]\s*|(?P<monthname>'+ '|'.join(MONTHS)+r')\s+)(?P<year>20\d{2})(?!\d)')
def expand_day_lists(s):
 def replace(m):
  days=list(map(int,re.findall(r'\d+',m['days'])))
  month=int(m['month']) if m['month'] else MONTHS.index(m['monthname'])+1
  year=int(m['year'])
  if days!=list(range(days[0],days[-1]+1)):
   return ' belirsiz tarih listesi '
  try:
   start=datetime(year,month,days[0]).strftime('%d.%m.%Y')
   end=datetime(year,month,days[-1]).strftime('%d.%m.%Y')
  except ValueError:
   return ' belirsiz tarih listesi '
  return start+' - '+end
 return DAY_LIST.sub(replace,s)
def period(body):
 s=re.sub(DAYS,' ',norm(body).replace('[',' ').replace(']',' ').replace('|',' '))
 s=expand_day_lists(re.sub(r'\s+',' ',s))
 # Split out the interview and exam periods before searching.
 starts=set();ends=set();opening=set();closing=set()
 def add(a,b,o='',c=''):
  if a:starts.add(a)
  if b:ends.add(b)
  if o:opening.add(o)
  if c:closing.add(c)
 for m in re.finditer(LABEL,s):
  seg=re.split(STOP,s[m.start():m.end()+320],maxsplit=1)[0]
  if re.match(r'(?:basvuru|muracaat) (?:sonuc|sahibi|ucreti|belgeleri)',seg):continue
  ds=list(re.finditer(D,seg))
  if not ds:continue
  x=ds[0]
  if x.start()>230:continue
  before=seg[:x.start()]
  if re.search(r'(?:dogum|yasi|kpss|kararname|sayili|kanunu|resmi gazete|tarihli ve)',before):continue
  if len(ds)>=2:
   y=ds[1];gap=seg[x.end():y.start()]
   gap=re.sub(r'\(baslangi[csg]\)','',gap)
   if len(gap)<102 and re.fullmatch(r"[\s(),.:/0-9'\-]*(?:(?:tarih(?:inde|i|inden|leri)?|saat|da|de|ta|te|dan|den|tan|ten|itibaren|itibariyla|baslayip|baslayacak|baslar|olup|baslayarak|ile|ve|arasinda|ila|basvuru(?:lar(?:i)?)?|bitis|son|tarihine|kadar|baslayacaktir)[\s(),.:/0-9'\-]*)+",gap) or re.fullmatch(r'\s*(?:-|/|ile|ve)\s*',gap):
    if re.search(r'-|\b(?:ile|ve|ila|baslayip|baslayacak|baslayarak|itibaren|bitis|son|tarihinden)\b|\bden\b|\bdan\b',gap):
     add(date(x[0]),date(y[0]),time_after(gap),time_after(seg[y.end():]))
  if len(ds)>=2 and re.fullmatch(r'\s*\('+TIME+r'\)\s*(?:-|ile)\s*',gap):
   add(date(x[0]),date(y[0]),time_after(gap),time_after(seg[y.end():]))
  dayrange=re.match(r"\s*(?:/|,|saat)?\s*("+TIME+r")\s*-\s*("+TIME+r")",seg[x.end():])
  if dayrange:add(date(x[0]),date(x[0]),dayrange[1].replace('.',':').zfill(5),dayrange[2].replace('.',':').zfill(5))
  if re.match(r'basvuru (?:tarihleri|tarihi|suresi|donemi)',before):
   short=re.search(r'\b(\d{1,2})\s*-\s*$',before)
   if short:
    try:
     b=date(x[0]);a=datetime.fromisoformat(b).replace(day=int(short[1])).date().isoformat()
     if a<=b:add(a,b,'',time_after(seg[x.end():]))
    except ValueError:pass
 # Some official texts attach Turkish case suffixes directly to clock values.
 for m in re.finditer(LABEL+r"\s*[, :]*("+D+r")\s*(?:tarihinde\s*)?saat\s*("+TIME+r")\s*['’]?(?:dan|den|tan|ten)\s*[, ]*("+D+r")\s*(?:tarihinde\s*)?saat\s*("+TIME+r")\s*['’]?(?:a|e|ya|ye)?\s*kadar",s):
  add(date(m[1]),date(m[3]),m[2].replace('.',':').zfill(5),m[4].replace('.',':').zfill(5))
 for m in re.finditer(LABEL+r"\s*[, :]*("+D+r")\s*(?:tarihinde\s*)?(?:saat\s*("+TIME+r")\s*['’]?(?:da|de|ta|te)?\s*)?baslayacak(?: olup| ve)?[, ]+(?:basvurular(?:i)?\s+)?("+D+r")\s*(?:tarihi(?:nde)?\s*)?(?:saat\s*("+TIME+r")\s*['’]?(?:da|de|ta|te)?\s*)?sona erecektir",s):
  add(date(m[1]),date(m[3]),(m[2] or '').replace('.',':').zfill(5) if m[2] else '',(m[4] or '').replace('.',':').zfill(5) if m[4] else '')
 for pat,is_end in [(START,False),(END,True)]:
  for m in re.finditer(pat+r'(?: ve saati)?\s*[:\- ]*('+D+r')',s):
   v=date(m[1]);c=time_after(s[m.end():])
   if is_end:add('',v,'',c)
   else:add(v,'',c)
 # The application label can follow both clocks in a ministry notice.
 for m in re.finditer(r'('+D+r')\s+tarihinde saat\s+('+TIME+r")\s*'?(?:da|de|ta|te)\s+baslayip\s+("+D+r")\s+tarihinde saat\s+("+TIME+r")\s*'?(?:da|de|ta|te)\s+sona erecek basvuru suresi",s):
  add(date(m[1]),date(m[3]),m[2].replace('.',':').zfill(5),m[4].replace('.',':').zfill(5))
 # Application windows where the label follows the dates.
 for m in re.finditer(r'('+D+r')\s*(?:-|ile|ila)\s*('+D+r')\s+tarihleri arasinda\s+(?:elektronik (?:olarak|ortamda) )?(?:basvuru(?:lar)? (?:yapil|alin)|muracaat edil)',s):
  add(date(m[1]),date(m[2]))
 if re.search(r'basvuru (?:tarihleri|suresi).{0,40}baslangic tarihi',s):
  for m in re.finditer(r'baslangic tarihi\s*:?\s*('+D+r').{0,55}?bitis tarihi\s*:?\s*('+D+r')',s):
   add(date(m[1]),date(m[2]),'',time_after(s[m.end():]))
 for m in re.finditer(r"basvurular,? baslangi[cg] tarihinde saat ("+TIME+r").{0,60}bitis tarihinde saat ("+TIME+r")",s):
  if starts and ends:add('','',m[1].replace('.',':').zfill(5),m[2].replace('.',':').zfill(5))
 if not starts and not ends and re.search(r'basvuru (?:tarihleri|donemi|suresi)|muracaat tarihleri',s):
  a,b,c,f=legacy(s)
  if not f and a and b:add(a,b,'',c)
 a=next(iter(starts)) if len(starts)==1 else ''
 b=next(iter(ends)) if len(ends)==1 else ''
 if a and b:
  for m in re.finditer(D,s):
   # Also read explicit closing clocks for ranges found via the legacy date format.
   if date(m[0])==b and re.search(r'tarihleri arasinda\s*(?:son gun\s*)?saat',s[m.end():m.end()+55]):
    clock=time_after(s[m.end():])
    if clock:closing.add(clock)
 if a and b:
  for m in re.finditer(r'('+D+r')\s*(?:tarihinde\s*)?saat\s*('+TIME+r')\s*[\x27]?(?:a|e|ye|ya)?\s*kadar\s+(?:elden teslim|basvurular? (?:yapil|alin)|basvuru yapil)',s):
   if date(m[1])==b and re.search(r'basvurular? .{0,280}$',s[max(0,m.start()-300):m.start()]):closing.add(m[2].replace('.',':').zfill(5))
 for values in (opening,closing):
  for v in list(values):
   if len(v)==8 and v.endswith(':00'):values.discard(v[:5])
 conflict=any(len(v)>1 for v in (starts,ends,opening,closing)) or bool(a and b and a>b)
 return a,b,next(iter(closing),''),conflict,next(iter(opening),'')
def dates(body):
 return period(body)[:4]


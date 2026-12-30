"""Validate a recently prepared live snapshot or request a fresh crawl."""
import json,sys,os,re
from pathlib import Path
from datetime import datetime, timedelta
from scan import TARGET_CITIES,later_today,active_window,last_day_unknown,ok,source_domain,ZoneInfo,critical_coverage

def verify():
 raw=Path('docs/data.js').read_text()
 if not raw.startswith('window.DATA='):raise ValueError('Beklenmeyen veri biçimi')
 data=json.loads(raw[12:])
 t=datetime.fromisoformat(data['generated'])
 now=datetime.now(ZoneInfo('Europe/Istanbul'))
 if data['version']!=9 or data.get('iskurTransport')!=4 or data.get('rssTransport')!=3 or data.get('coverageRevision')!=3 or not timedelta(minutes=-2)<=now-t<=timedelta(hours=1):raise ValueError('Yeni tarama gerekiyor')
 if not 0<data['readable']<=data['inspected']:raise ValueError('Okunan belge yok')
 sources=data['sources'];seen=set()
 rss=sources['Kariyer Kapısı']
 if data.get('coverage')!=critical_coverage(sources) or data['coverage']['gazetteTotal']!=21:raise ValueError('Kritik kaynak kapsamı eksik veya tutarsız')
 for n,x in sources.items():
  if not 0<=x.get('read',0)<=x.get('inspected',0):raise ValueError('Kaynak sayaçları uyuşmuyor')
  if n.startswith('İŞKUR') and set(x.get('cityIndex',{}))!=set(TARGET_CITIES):raise ValueError('İŞKUR il tarama kaydı eksik')
  if 'liveCount' in x and not x.get('indexError',x.get('error')) and x['url'] not in data['criticalCatalog']:raise ValueError('Kritik dizin kaydedilemedi')
 if rss.get('liveCount')!=rss['count']:raise ValueError('RSS canlı kayıt sayısı tutarsız')
 if rss['verified']+len(rss['audit'])!=rss['count']:raise ValueError('Eksik RSS tanı kaydı')
 if not 0<=rss.get('gazetteVerified',-1)<=rss['verified']:raise ValueError('Resmî Gazete doğrulama sayısı geçersiz')
 if sum(x.get('read',0) for x in sources.values())!=data['readable']:raise ValueError('Okuma sayıları uyuşmuyor')
 if sum(x.get('inspected',0) for x in sources.values())!=data['inspected']:raise ValueError('Tarama sayıları uyuşmuyor')
 if data.get('scope')!=list(TARGET_CITIES) or data['notices'] or data['timed']['notices']:raise ValueError('Üç il kapsamı dışında veri')
 timed=data['timed']['rows']
 pending=data['pending']
 for r in data['rows']+data['notices']+timed+pending:
  if r.get('city') not in TARGET_CITIES or r.get('kind') not in ('PDR','İdari'):raise ValueError('İl veya mezuniyet kapsamı dışında ilan')
  if any(v and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?',v) for v in [r.get('clock'),r.get('opening')]):raise ValueError('Geçersiz başvuru saati')
  if r in pending:
   valid_dates=last_day_unknown(r['start'],r['end'],r['clock'],False,t) and bool(r.get('recheckReason'))
  else:valid_dates=later_today(r['start'],r['end'],r['clock'],False,t,r['opening']) if r in timed else active_window(r['start'],r['end'],r['clock'],False,t,r['opening'])=='active'
  if not r['verifiedDates'] or not valid_dates:raise ValueError('Geçersiz tarih')
  if r.get('recheckReason') and (not r.get('lastVerified') or r['lastVerified']!=r['seen'] or not r['start']<=r['lastVerified']<=t.date().isoformat()):raise ValueError('Eski doğrulama tarihi eksik veya geçersiz')
  if r['id'] in seen:raise ValueError('Tekrarlı kayıt')
  seen.add(r['id'])
  if not ok(r['url']) or any(r.get(k) and not ok(r[k]) for k in ('apply','kariyer','document')):raise ValueError('Resmî bağlantı eksik')
  if r.get('kariyer') and source_domain(sources[r['source']]['url'])!=source_domain(r['url']):raise ValueError('Kurum adı ve duyuru alan adı farklı')
 print('Okunan belge:',data['readable'],'Kadro:',len(data['rows']),'Diğer açık ilan:',len(data['notices']))
if __name__=='__main__':
 if '--check' in sys.argv:
  try:verify();ready='true'
  except Exception as e:print(e);ready='false'
  with open(os.environ['GITHUB_OUTPUT'],'a') as f:print('ready='+ready,file=f)
 else:verify()


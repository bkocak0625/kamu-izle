"""Bounded downloads from the official İŞKUR origin; no stale offline fallback."""
import hashlib
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter

LIMIT = 25_000_000
RANGE_SIZE = 512*1024
RECOVERY_BUDGET = 15*60
recovery_used = 0
BASE_HEADERS = {
    'User-Agent': 'KamuIzle/5.0 (public recruitment announcements)',
    'Accept': 'application/pdf, application/octet-stream, text/html;q=0.8, */*;q=0.5',
    'Accept-Encoding': 'identity',
}
LOCAL = threading.local()

def official(url):
    p = urlparse(url)
    return p.scheme == 'https' and p.hostname in ('www.iskur.gov.tr', 'iskur.gov.tr') and not p.username and not p.password and p.port in (None, 443)

def pdf_url(url):
    return urlparse(url).path.lower().endswith('.pdf')

def valid_pdf(body):
    return body.startswith(b'%PDF-') and b'%%EOF' in body[-4096:] and len(body) <= LIMIT

def strong(tag):
    return bool(tag and re.fullmatch(r'"[^"\r\n]+"', tag))

def cache_paths(url):
    root=Path(os.environ.get('KAMU_CACHE','.kamu-cache'))/'iskur'
    key=hashlib.sha256(url.encode()).hexdigest()
    return root/(key+'.pdf'),root/(key+'.json')

def cached(url):
    path,meta=cache_paths(url)
    try:
        info=json.loads(meta.read_text())
        if path.stat().st_size > LIMIT:return None
        body=path.read_bytes()
        if strong(info.get('etag')) and info.get('sha')==hashlib.sha256(body).hexdigest() and valid_pdf(body):
            return body,info['etag']
    except (OSError,ValueError,TypeError,AttributeError):pass
    return None

def remember(url,body,tag):
    if not strong(tag) or not valid_pdf(body):return
    path,meta=cache_paths(url)
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        for target,data in [(path,body),(meta,json.dumps({'etag':tag,'sha':hashlib.sha256(body).hexdigest()}).encode())]:
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                tmp=Path(f.name)
                f.write(data)
            tmp.replace(target)
    except OSError:pass

def partial_paths(url):
    path,_=cache_paths(url)
    return path.with_suffix('.part'),path.with_suffix('.part.json')

def load_partial(url):
    path,meta=partial_paths(url)
    try:
        info=json.loads(meta.read_text())
        if time.time()-path.stat().st_mtime>2*86400 or path.stat().st_size>LIMIT:return None
        body=path.read_bytes()
        if strong(info.get('etag')) and body.startswith(b'%PDF-') and len(body)<info['total']<=LIMIT and info['sha']==hashlib.sha256(body).hexdigest():
            return Interrupted('Önceki eksik aktarım',body,info['etag'],info['total'])
    except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
    return None

def save_partial(url,body,tag,total):
    if not strong(tag) or not body.startswith(b'%PDF-') or not len(body)<total<=LIMIT:return
    path,meta=partial_paths(url)
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        for target,data in [(path,body),(meta,json.dumps({'etag':tag,'total':total,'sha':hashlib.sha256(body).hexdigest()}).encode())]:
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                tmp=Path(f.name);f.write(data)
            tmp.replace(target)
    except OSError:pass

def clear_partial(url):
    for p in partial_paths(url):
        try:p.unlink(missing_ok=True)
        except OSError:pass

def prune():
    root=Path(os.environ.get('KAMU_CACHE','.kamu-cache'))/'iskur'
    total=0
    for path in sorted([*root.glob('*.pdf'),*root.glob('*.part')],key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            st=path.stat()
            if time.time()-st.st_mtime>(2 if path.suffix=='.part' else 14)*86400 or total+st.st_size>150_000_000:
                path.unlink();(path.with_suffix('.json') if path.suffix=='.pdf' else path.with_suffix('.part.json')).unlink(missing_ok=True)
            else:total+=st.st_size
        except OSError:pass

class Interrupted(requests.exceptions.ConnectionError):
    def __init__(self, message, partial=b'', etag='', total=0, offset=0):
        super().__init__(message)
        self.partial,self.etag,self.total,self.offset=partial,etag,total,offset

def http_error(status,url):
    r=requests.Response();r.status_code=status;r.url=url
    return requests.exceptions.HTTPError('HTTP '+str(status),response=r)

class Deferred(requests.exceptions.ConnectionError):
    """The source needs time to recover; do not immediately retry."""
class HostPacer:
    def __init__(self,now=time.monotonic,sleep=time.sleep):
        self.now,self.sleep=now,sleep
        self.next_at=0;self.failures=0;self.stopped=False
    def remaining(self):
        return max(0,self.next_at-self.now())
    def before(self):
        if self.stopped:raise Deferred('İŞKUR erişimi durduruldu (sunucu kısıtlaması)')
        wait=self.remaining()
        if wait>15:raise Deferred('İŞKUR geçici bağlantı molası')
        if wait:self.sleep(wait)
    def success(self):
        self.failures=0;self.next_at=self.now()+1.5
    def failure(self,exc):
        if isinstance(exc,Deferred):return
        if isinstance(exc,Interrupted) and exc.partial:
            self.success();return
        code=exc.response.status_code if isinstance(exc,requests.exceptions.HTTPError) and exc.response is not None else None
        if code in (403,429):
            # Respect explicit access restriction, not an invitation to switch transports.
            self.stopped=True
            print('İŞKUR erişim kısıtlaması:',code,'- bu taramada yeni istek yok',flush=True)
            return
        if isinstance(exc,requests.exceptions.SSLError):
            self.stopped=True;return
        if code is not None and code not in (500,502,503,504):
            self.success();return
        if not isinstance(exc,(requests.exceptions.ConnectionError,requests.exceptions.Timeout,requests.exceptions.ChunkedEncodingError,requests.exceptions.HTTPError)):
            return
        self.failures+=1
        delay=min(120,5*2**min(self.failures-1,5))
        if code in (503,429):
            after=exc.response.headers.get('Retry-After','')
            try:delay=max(delay,int(after))
            except (ValueError,TypeError):
                try:delay=max(delay,(parsedate_to_datetime(after)-datetime.now(timezone.utc)).total_seconds())
                except (ValueError,TypeError,OverflowError):pass
        self.next_at=self.now()+max(0,delay)
        if delay>15:print('İŞKUR bağlantı molası:',round(delay),'sn',flush=True)
PACING=HostPacer()

def paced(fn,url,headers):
    PACING.before()
    try:
        result=fn(url,headers)
    except Exception as e:
        PACING.failure(e);raise
    PACING.success()
    return result

def requests_once(url,headers):
    return paced(_requests_once,url,headers)

def _requests_once(url,headers):
    if not hasattr(LOCAL,'session'):
        s=requests.Session();s.headers.update(BASE_HEADERS)
        s.mount('https://',HTTPAdapter(max_retries=0))
        LOCAL.session=s
    deadline=time.monotonic()+32
    for _ in range(4):
        if not official(url):raise ValueError('İŞKUR dışı yönlendirme')
        with LOCAL.session.get(url,headers=headers,stream=True,allow_redirects=False,timeout=(7,13)) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers['Location']);continue
            if r.status_code==304:return 304,r.headers,b''
            r.raise_for_status()
            try:total=int(r.headers.get('Content-Length','0'))
            except ValueError:total=0
            if total>LIMIT:raise ValueError('Belge 25 MB sınırını aşıyor')
            data=bytearray()
            try:
                for chunk in r.iter_content(16*1024):
                    data.extend(chunk)
                    if len(data)>LIMIT:raise ValueError('Belge 25 MB sınırını aşıyor')
                    if time.monotonic()>deadline:raise requests.exceptions.Timeout('İndirme zaman aşımı')
            except (requests.exceptions.ConnectionError,requests.exceptions.Timeout,requests.exceptions.ChunkedEncodingError) as e:
                if r.status_code==200 and r.headers.get('Content-Encoding','identity').lower()=='identity' and 'bytes' in r.headers.get('Accept-Ranges','').lower() and strong(r.headers.get('ETag')) and 0<len(data)<total<=LIMIT and data.startswith(b'%PDF-'):
                    raise Interrupted(str(e),bytes(data),r.headers['ETag'],total) from e
                m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',r.headers.get('Content-Range',''))
                if r.status_code==206 and m and strong(r.headers.get('ETag')) and r.headers.get('Content-Encoding','identity').lower()=='identity':
                    start,end,whole=map(int,m.groups())
                    if 0<len(data)<end-start+1 and 0<=start<=end<whole<=LIMIT:
                        raise Interrupted(str(e),bytes(data),r.headers['ETag'],whole,start) from e
                raise
            return r.status_code,r.headers,bytes(data)
    raise ValueError('İŞKUR yönlendirme sınırı')

def curl_once(url,headers):
    return paced(_curl_once,url,headers)

def _curl_once(url,headers):
    # Alternate HTTP transport, same public URL, TLS verification remains enabled.
    deadline=time.monotonic()+24
    for _ in range(4):
        if not official(url):raise ValueError('İŞKUR dışı yönlendirme')
        left=deadline-time.monotonic()
        if left<=0:raise requests.exceptions.Timeout('İŞKUR curl zaman aşımı')
        with tempfile.TemporaryDirectory() as tmp:
            body=Path(tmp)/'body';head=Path(tmp)/'headers'
            cmd=['curl','--silent','--show-error','--http2','--proto','=https','--connect-timeout','7','--max-time',str(max(1,int(left))), '--max-filesize',str(LIMIT),'--dump-header',str(head),'--output',str(body),'--write-out','%{http_code}']
            for k,v in {**BASE_HEADERS,**headers}.items():cmd.extend(['--header',k+': '+v])
            if headers.get('Accept-Encoding','identity')!='identity':cmd.append('--compressed')
            cmd.extend(['--',url])
            try:p=subprocess.run(cmd,capture_output=True,timeout=left+2)
            except subprocess.TimeoutExpired as e:raise requests.exceptions.Timeout('İŞKUR curl zaman aşımı') from e
            if p.returncode:
                if p.returncode==28:raise requests.exceptions.Timeout('İŞKUR curl zaman aşımı')
                raise requests.exceptions.ConnectionError('İŞKUR curl: '+p.stderr.decode(errors='replace')[:150])
            status=int(p.stdout)
            # Last HTTP block (a proxy may prepend CONNECT headers).
            blocks=re.split(r'\r?\n\r?\n',head.read_text(encoding='iso-8859-1'))
            fields=requests.structures.CaseInsensitiveDict()
            for b in reversed(blocks):
                if b.startswith('HTTP/'):
                    for line in b.splitlines()[1:]:
                        if ':' in line:
                            k,v=line.split(':',1);fields[k]=v.strip()
                    break
            if status in (301,302,303,307,308) and fields.get('Location'):
                url=urljoin(url,fields['Location']);continue
            if status not in (200,206,304):
                exc=http_error(status,url);exc.response.headers.update(fields);raise exc
            if body.exists() and body.stat().st_size>LIMIT:raise ValueError('Belge 25 MB sınırını aşıyor')
            return status,fields,body.read_bytes() if body.exists() else b''
    raise ValueError('İŞKUR yönlendirme sınırı')

def finish(url,result,stored,partial=None):
    status,headers,body=result
    tag=headers.get('ETag','')
    if status==304:
        if not stored or (tag and tag!=stored[1]):raise ValueError('İŞKUR 304 önbelleği doğrulanamadı')
        remember(url,stored[0],stored[1])
        print('İŞKUR 304: doğrulanmış PDF önbelleği',url,flush=True)
        return stored[0]
    if status==206:
        if not partial:raise ValueError('Beklenmeyen kısmi İŞKUR belgesi')
        m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',headers.get('Content-Range',''))
        if not m or tuple(map(int,m.groups()))!=(len(partial.partial),partial.total-1,partial.total) or tag!=partial.etag or len(body)!=partial.total-len(partial.partial):
            raise ValueError('İŞKUR parça aralığı doğrulanamadı')
        body=partial.partial+body
    elif status!=200:raise http_error(status,url)
    if pdf_url(url) or body.startswith(b'%PDF-'):
        if not valid_pdf(body):raise Interrupted('Eksik veya geçersiz İŞKUR PDF')
        remember(url,body,tag)
        clear_partial(url)
    return body

def resume(url,partial):
    # Small, validator-protected range requests avoid restarting a large PDF.
    # Do not keep hammering a failing source after a bounded recovery budget.
    global recovery_used
    begin=time.monotonic()
    budget=min(150,RECOVERY_BUDGET-recovery_used)
    if budget<5:raise requests.exceptions.Timeout('İŞKUR parça indirme günlük süre sınırı')
    if partial.offset!=0 or not strong(partial.etag) or not partial.partial.startswith(b'%PDF-') or not len(partial.partial)<partial.total<=LIMIT:
        raise ValueError('İŞKUR başlangıç parçası doğrulanamadı')
    data=bytearray(partial.partial)
    save_partial(url,bytes(data),partial.etag,partial.total)
    print('İŞKUR parça kurtarma:',len(data),'/',partial.total,url,flush=True)
    failures=0
    try:
        for _ in range(10):
            if time.monotonic()-begin>=budget:break
            offset=len(data);end=min(offset+RANGE_SIZE,partial.total)-1
            headers={'Range':f'bytes={offset}-{end}','If-Range':partial.etag}
            try:
                status,fields,chunk=requests_once(url,headers)
                if status==200:return finish(url,(status,fields,chunk),None)
                m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',fields.get('Content-Range',''))
                if status!=206 or not m or tuple(map(int,m.groups()))!=(offset,end,partial.total) or fields.get('ETag')!=partial.etag or len(chunk)!=end-offset+1:
                    raise ValueError('İŞKUR parça aralığı doğrulanamadı')
            except Interrupted as e:
                if e.offset!=offset or e.total!=partial.total or e.etag!=partial.etag or not 0<len(e.partial)<=end-offset+1:
                    # If If-Range fell back to a changed full file, keep only the new prefix.
                    if e.offset==0 and e.partial.startswith(b'%PDF-') and strong(e.etag):
                        clear_partial(url);save_partial(url,e.partial,e.etag,e.total)
                    raise
                chunk=e.partial
            except (requests.exceptions.ConnectionError,requests.exceptions.Timeout,requests.exceptions.ChunkedEncodingError,requests.exceptions.HTTPError) as e:
                if isinstance(e,requests.exceptions.HTTPError) and e.response.status_code in (404,410,416):clear_partial(url)
                if isinstance(e,(Deferred,requests.exceptions.SSLError)) or (isinstance(e,requests.exceptions.HTTPError) and e.response.status_code not in (500,502,503,504)):raise
                failures+=1
                if failures>=2:raise
                time.sleep(4)
                continue
            data.extend(chunk);failures=0
            if len(data)<partial.total:save_partial(url,bytes(data),partial.etag,partial.total)
            if len(data)==partial.total:
                result=finish(url,(200,{'ETag':partial.etag},bytes(data)),None)
                print('İŞKUR parça kurtarma başarılı:',len(result),url,flush=True)
                return result
        raise requests.exceptions.Timeout('İŞKUR parça indirme süre/istek sınırı')
    finally:
        recovery_used+=time.monotonic()-begin

def fetch(url):
    if not official(url):raise ValueError('İŞKUR dışı bağlantı')
    stored=cached(url) if pdf_url(url) else None
    incomplete=load_partial(url) if pdf_url(url) and not stored else None
    if incomplete:return resume(url,incomplete)
    headers={'If-None-Match':stored[1]} if stored else {}
    try:return finish(url,requests_once(url,headers),stored)
    except (requests.exceptions.ConnectionError,requests.exceptions.Timeout,requests.exceptions.ChunkedEncodingError,requests.exceptions.HTTPError) as e:
        # Do not retry explicit denial, missing documents or rate limits.
        if isinstance(e,(Deferred,requests.exceptions.SSLError)) or (isinstance(e,requests.exceptions.HTTPError) and e.response.status_code not in (500,502,503,504)):raise
        partial=e if isinstance(e,Interrupted) and e.partial else None
        session=getattr(LOCAL,'session',None)
        if session is not None:session.close();del LOCAL.session
        time.sleep(1)
        if partial:return resume(url,partial)
        # If the first connection failed before any bytes arrived, use a small
        # public range probe rather than restart a potentially huge transfer.
        result=curl_once(url,{'Range':f'bytes=0-{RANGE_SIZE-1}'} if pdf_url(url) and not stored else headers)
        status,fields,body=result
        if status==206:
            m=re.fullmatch(r'bytes 0-(\d+)/(\d+)',fields.get('Content-Range',''))
            tag=fields.get('ETag','')
            if not m or not strong(tag) or not body.startswith(b'%PDF-'):raise ValueError('İŞKUR ilk parça doğrulanamadı')
            end,total=map(int,m.groups())
            if end!=min(RANGE_SIZE,total)-1 or len(body)!=end+1 or not 0<len(body)<=total<=LIMIT:raise ValueError('İŞKUR ilk parça uzunluğu doğrulanamadı')
            if len(body)==total:return finish(url,(200,fields,body),None)
            return resume(url,Interrupted('İlk parça',body,tag,total))
        result=finish(url,result,stored)
        print('İŞKUR alternatif aktarım başarılı:',url,flush=True)
        return result

def fetch_index(url):
    """HTML uses compression; never apply PDF range/cache semantics to a page."""
    if not official(url):raise ValueError('İŞKUR dışı bağlantı')
    headers={'Accept':'text/html,application/xhtml+xml','Accept-Encoding':'gzip, deflate'}
    def complete(result):
        status,_,body=result
        if status!=200:raise http_error(status,url)
        if b'</html>' not in body[-4096:].lower():raise Interrupted('İŞKUR HTML eksik')
        return body
    try:return complete(requests_once(url,headers))
    except (requests.exceptions.ConnectionError,requests.exceptions.Timeout,requests.exceptions.ChunkedEncodingError,requests.exceptions.HTTPError) as e:
        if isinstance(e,(Deferred,requests.exceptions.SSLError)) or (isinstance(e,requests.exceptions.HTTPError) and e.response.status_code not in (500,502,503,504)):raise
        session=getattr(LOCAL,'session',None)
        if session is not None:session.close();del LOCAL.session
        time.sleep(1)
        return complete(curl_once(url,headers))

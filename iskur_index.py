"""Read each official city page independently; preserve last known URL catalogs."""
import hashlib
import json
import os
import re
import tempfile
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode,urljoin,urlparse

from lxml import html
from iskur_http import official

# Observed in the official map's id and data-iladi attributes.
ROUTES={'Ankara':'ankara','Antalya':'antalya','Eskişehir':'eskisehir'}

def text(node):
    return ' '.join(' '.join(node.itertext()).split())

def route_url(base,city,slug):
    return base+'?'+urlencode({'idId':slug,'il':city})

def catalog_path(base,city):
    root=Path(os.environ.get('KAMU_CACHE','.kamu-cache'))/'iskur-index'
    return root/(hashlib.sha256((base+'|'+city).encode()).hexdigest()+'.json')

def load_catalog(base,city,today):
    try:
        path=catalog_path(base,city)
        if path.exists():data=json.loads(path.read_text())
        else:data=json.loads(Path('iskur_catalog_seed.json').read_text()).get(base+'|'+city,{})
        day=date.fromisoformat(data['day'])
        if not 0<=(date.fromisoformat(today)-day).days<=(7 if path.exists() else 1):return []
        return [tuple(r) for r in data['rows'] if len(r)==5 and r[2]==city and official(r[1]) and (not r[4] or r[4]>=today)]
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return []

def save_catalog(base,city,today,rows):
    path=catalog_path(base,city)
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf-8',delete=False) as f:
            tmp=Path(f.name);json.dump({'day':today,'rows':rows},f,ensure_ascii=False)
        tmp.replace(path)
    except OSError:pass

def parse_city(raw,url,city,norm,parse_date):
    a=html.fromstring(raw.decode('utf-8-sig'))
    heading=next((h for h in a.xpath('//h1|//h2|//h3|//h4') if norm(text(h))==norm(city+' iline ait İlanlar')),None)
    if heading is None:raise ValueError('İl başlığı doğrulanamadı')
    section=heading.getparent()
    controls=[g for g in a.xpath('//*[@data-iladi and @data-count]') if norm(g.get('data-iladi',''))==norm(city)]
    expected=None
    if controls and controls[0].get('data-count','').isdigit():expected=int(controls[0].get('data-count'))
    rows=[];problem=''
    for l in section.xpath('.//*[@data-file-url]'):
        td=l.xpath('./td')
        v=urljoin(url,l.get('data-file-url',''))
        if len(td)<2 or not l.get('data-file-url') or not official(v):
            problem='Bazı satır bağlantıları doğrulanamadı';continue
        title=text(td[1])+' · '+text(td[0]).split('(')[0].strip()
        listed=parse_date(text(td[0]))
        if not listed:
            problem='Bazı liste tarihleri okunamadı'
        if listed and re.search(r'\b00:00(?::00)?\b',text(td[0])):
            listed=(date.fromisoformat(listed)-timedelta(days=1)).isoformat()
        rows.append((title,v,city,'',listed))
    if not rows and norm(city+' iline ait ilan bulunamadı') not in norm(text(section)):
        raise ValueError('Boş ilan listesi doğrulanamadı')
    if expected is not None and expected!=len(rows):
        problem='İl ilan sayısı uyuşmuyor (%d/%d)'%(len(rows),expected)
    return rows,problem

def collect(base,get,norm,parse_date,today,why):
    result=[];fresh=set();stale=set();errors=[];states={}
    # Direct city links do not require a successful main map download.
    unresolved=[]
    for city,slug in ROUTES.items():
        try:
            u=route_url(base,city,slug)
            rows,problem=parse_city(get(u),u,city,norm,parse_date)
            if not problem:
                save_catalog(base,city,today,rows);states[city]={'state':'ok','count':len(rows)}
                result.extend(rows);fresh.update(r[1] for r in rows);continue
            result.extend(rows);fresh.update(r[1] for r in rows)
            unresolved.append((city,slug,problem,rows))
        except Exception as e:unresolved.append((city,slug,why(e),[]))
    # Only if an actual city route changes, inspect the public map once for its new id.
    # Timeouts alone do not trigger another full map download.
    changed=[x for x in unresolved if 'başlığı doğrulanamadı' in x[2]]
    alternatives={}
    if changed:
        try:
            a=html.fromstring(get(base).decode('utf-8-sig'))
            for g in a.xpath('//*[@data-iladi and @data-count and @id]'):
                for city in ROUTES:
                    if norm(g.get('data-iladi',''))==norm(city) and re.fullmatch(r'[a-zA-Z0-9_-]+',g.get('id','')):
                        alternatives[city]=g.get('id')
        except Exception:pass
    for city,slug,problem,seen in unresolved:
        if alternatives.get(city) and alternatives[city]!=slug:
            try:
                u=route_url(base,city,alternatives[city])
                rows,p=parse_city(get(u),u,city,norm,parse_date)
                if not p:
                    save_catalog(base,city,today,rows);states[city]={'state':'ok','count':len(rows)}
                    result.extend(rows);fresh.update(r[1] for r in rows);continue
            except Exception:pass
        old=[r for r in load_catalog(base,city,today) if r[1] not in fresh]
        result.extend(old);stale.update(r[1] for r in old)
        states[city]={'state':'partial' if seen else 'unavailable','count':len(seen),'catalog':len(old),'error':problem}
        errors.append(city+': '+problem)
    # Fresh evidence always wins if a URL is present under multiple relevant cities.
    stale-=fresh
    unique=list(dict.fromkeys(result))
    return unique,fresh,stale,states,errors

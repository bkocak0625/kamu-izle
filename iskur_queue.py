"""Fair, bounded scheduling for the single İŞKUR transport."""
from collections import deque
import time

TRANSIENT=('Zaman aşımı','Bağlantı kurulamadı','HTTP 500','HTTP 502','HTTP 503','HTTP 504','İŞKUR geçici bağlantı molası')
def retryable(label):
    return any(label.startswith(x) for x in TRANSIENT)

def arrange(items,known):
    known_items=[x for x in items if x[1] in known]
    others=[x for x in items if x[1] not in known]
    memur=deque(x for x in others if x[-1]=='İŞKUR memur')
    worker=deque(x for x in others if x[-1]!='İŞKUR memur')
    ordered=list(known_items)
    while memur or worker:
        if memur:ordered.append(memur.popleft())
        if worker:ordered.append(worker.popleft())
    return ordered

def run(items,known,inspect,pacer):
    started=time.monotonic()
    order=arrange(items,known);out={};retried=set();recovered=set();deferred=[]
    # Always try all URLs once, except where the host explicitly requests a stop.
    # A circuit-open result is recorded as unread; it is not a successful inspection.
    for item in order:
        if time.monotonic()-started>=50*60:
            result=([],False,0,{'error':'İŞKUR geçici bağlantı molası (tarama süre sınırı)'})
        elif pacer.stopped:
            result=([],False,0,{'error':'İŞKUR erişimi durduruldu (sunucu kısıtlaması)'})
        else:result=inspect(item)
        out[item[1]]=result
        if not result[1] and retryable(result[3].get('error','')):deferred.append(item)
    # Only failures due to temporary transport problems are retried. Never
    # repeat explicit access denial or a missing/removed resource.
    deadline=min(started+60*60,time.monotonic()+12*60)
    if deferred and not pacer.stopped:
        print('İŞKUR ikinci geçiş:',len(deferred),'geçici hatalı belge',flush=True)
    for item in arrange(deferred,known):
        if pacer.stopped or time.monotonic()>=deadline:break
        wait=pacer.remaining()
        # Avoid excessive waiting; keep remaining URLs as incomplete.
        if wait>180 or time.monotonic()+wait>=deadline:break
        if wait>0:time.sleep(wait)
        retried.add(item[1])
        result=inspect(item)
        out[item[1]]=result
        if result[1]:recovered.add(item[1])
    return out,retried,recovered

"""SPY only. One protected paper position per independent experiment."""
from datetime import datetime,timedelta
from html import escape
from math import isfinite
from collections import Counter
import json
from books import ET,close,lock
from core import NAMES
from simulator import FEE,require,Reject,quote,select
from scanner import _load
from source import save

ARMS=('Trend','Theta','Momentum','BCCS','TTM')
STEPS=(('signal',631),('entry',636),('exit',696))

def routes(choice):
    if choice.get('status')!='LOCKED' or choice.get('regime')=='UNKNOWN':
        return dict.fromkeys(ARMS,'GAP')
    if choice['regime']=='INVERTED':return dict.fromkeys(ARMS,'CASH')
    r=choice['returns_bp']
    a,b=r['SPY'],r['QQQ']
    trend=choice['route']
    momentum='CALL' if min(a,b)>=35 else 'PUT' if max(a,b)<=-35 else 'CASH'
    theta='FLY' if max(abs(a),abs(b))<=10 and max(choice['up'],choice['down'])<=7 else 'CASH'
    bccs='CREDIT' if max(a,b)<=-20 else 'CASH'
    return dict(Trend=trend,Theta=theta,Momentum=momentum,BCCS=bccs,
                TTM=next((v for v in (momentum,trend,theta) if v!='CASH'),'CASH'))

def contracts(raw,route):
    rows=raw['rows']
    if route=='CREDIT':
        spot=raw['spot']
        calls=[(r['strike'],code) for code,r in rows.items() if r['side']=='call' and r['strike']>spot]
        require(len(calls)>=2,'No OTM wings')
        a,b=[min(calls,key=lambda x:(round(abs(x[0]-spot*f),8),x[0])) for f in (1.01,1.02)]
        require(a[0]<b[0],'Collapsed wings')
        return {a[1]:-1,b[1]:1}
    if route=='FLY':
        c,p=select(raw,'call'),select(raw,'put')
        require(c['low']==p['high'],'Different centers')
        return {c['buy']:-1,p['buy']:-1,c['sell']:1,p['sell']:1}
    require(route in ('CALL','PUT'),'Unknown route')
    pair=select(raw,route.lower())
    return {pair['buy']:1,pair['sell']:-1}

def process(raw,t,stage,r):
    require(raw['symbol']=='SPY','Wrong ticker')
    if stage=='signal':
        r.update(legs=contracts(raw,r['route']),expiry=raw['expiry'])
    require(raw['expiry']==r['expiry'],'Changed expiry')
    legs=r['legs']
    require(all(k in raw['rows'] for k in legs),'Missing contract')
    quotes={k:quote(raw['rows'][k],t,stage) for k in legs}
    r[stage]=t.isoformat()
    r[stage+'_quotes']=quotes
    if stage=='signal':
        r.update(state='SELECTED')
        return
    fill=round(100*sum(q*quotes[k]['ask' if (q>0)==(stage=='entry') else 'bid'] for k,q in legs.items()),6)
    if stage=='entry':
        calls=sum(q for k,q in legs.items() if raw['rows'][k]['side']=='call')
        require(calls==0,'Unbounded call exposure')
        strikes=[raw['rows'][k]['strike'] for k in legs]
        def value(s):
            return round(100*sum(q*max(0,(s-raw['rows'][k]['strike'])*(1 if raw['rows'][k]['side']=='call' else -1)) for k,q in legs.items()),6)
        pay=[value(s) for s in [0]+strikes]
        low,high=min(pay),max(pay)
        fee=FEE*len(legs)/2
        require(low<fill and fill+fee<high,'Invalid entry or costs')
        r.update(state='OPEN',paid=fill,fee=fee,low=low,high=high,max_loss=round(fill+fee-low,6))
    else:
        require(r['low']<=fill<=r['high'],'Exit beyond payoff bounds')
        r.update(state='CLOSED',proceeds=fill,net=round(fill-r['paid']-r['fee'],6))

def snapshot(root,t,start):
    folder=root/'options'/str(t.date())
    fmt='%H%M%S%f'
    files=sorted((p for p in folder.glob('SPY_*.json') if start.strftime(fmt)<=p.stem.split('_')[-1]<=t.strftime(fmt)),key=lambda p:p.stem.split('_')[-1])
    if not files:return None
    raw,stamp,expiry=_load(files[0])
    require(start<=stamp<=t and 1<=(expiry-t.date()).days<=7 and close(expiry),'Invalid receipt or expiry')
    return raw,stamp

def advance(root,t,arm,route,at,desk):
    if route in ('CASH','GAP','BLOCKED'):return dict(route=route,state=route)
    r=dict(route=route,state='WAITING')
    for stage,m in STEPS:
        start=t.replace(hour=m//60,minute=m%60,second=0,microsecond=0)
        if t<start:break
        path=root/f'lab_{t.date()}_{arm}_{stage}.json'
        if path.exists():
            r=json.loads(path.read_text())
            require(r['route']==route and datetime.fromisoformat(r['recorded'])<=t,'Event mismatch')
        else:
            if arm=='TTM' and stage=='entry':
                reason=guard(desk,[])
                if reason!='PASS':
                    return lock(path,dict(r,recorded=t.isoformat(),state='BLOCKED',reason=reason))
            try:
                require(t<start+timedelta(minutes=3),'Missed receipt window')
                result=snapshot(root,t,start)
                if not result:break
                raw,stamp=result
                if stage=='entry':require(stamp>at,'Late choice')
                process(raw,stamp,stage,r)
            except (Reject,KeyError,ValueError,TypeError,OverflowError,AttributeError) as e:
                r.update(state='UNPRICED' if stage=='exit' else 'SKIPPED',reason=str(e) if isinstance(e,Reject) else 'Invalid quote')
            r=lock(path,dict(r,recorded=t.isoformat()))
        if r['state'] in ('SKIPPED','UNPRICED','BLOCKED'):break
    return r

def guard(desk,history):
    books=desk.get('books',{})
    if set(books)!={'last30','pead','pead500'} or any(not isinstance(x,list) for x in books.values()):
        return 'Missing book'
    if any(not x.startswith('USA ') for x in desk.get('issues',[])):return 'Audit exception'
    names=[s for values in books.values() for s in values]
    if 'SPY' in names or len(names)!=len(set(names)):return 'Overlap'
    if len(set(names)&set(NAMES))>=6:return 'Basket concentration'
    run=peak=0
    for row in history:
        if row['state'] in ('UNPRICED','OPEN','ERROR','UNRESOLVED','SELECTED'):return 'Prior risk unresolved'
    for row in history[-20:]:
        if row['state']=='CLOSED':
            if not isfinite(row['net']) or not 0<row['max_loss']<float('inf'):return 'Invalid risk'
            run+=row['net']/row['max_loss']
            peak=max(run,peak)
    if peak-run>=3:return '20-session drawdown'
    return 'PASS'

def logs(root,t):
    for path in sorted(root.glob('plan_????-??-??.json')):
        day=path.stem[5:]
        if day>str(t.date()):continue
        plan=json.loads(path.read_text())
        rows={}
        for arm,route in plan['arms'].items():
            r=dict(state=route if route in ('BLOCKED','CASH','GAP') else 'UNRESOLVED')
            for stage,_ in STEPS:
                p=root/f'lab_{day}_{arm}_{stage}.json'
                if not p.exists():break
                r=json.loads(p.read_text())
                if r['state'] in ('SKIPPED','UNPRICED','BLOCKED'):break
            rows[arm]=r
        yield day,rows

def run(root,t,choice,desk):
    t=t.astimezone(ET)
    if close(t.date())!=960 or choice.get('status')!='LOCKED':return dict(status='NO LOCK')
    at=datetime.fromisoformat(choice['at']).astimezone(ET)
    require(at.date()==t.date() and at<=t and 631<=at.hour*60+at.minute<634,'Decision mismatch')
    path=root/f'plan_{t.date()}.json'
    if not path.exists():
        arms=routes(choice)
        reason=guard(desk,[rows['TTM'] for d,rows in logs(root,t) if d<str(t.date())])
        if t.hour*60+t.minute>=634:
            arms=dict.fromkeys(ARMS,'GAP')
            reason='Late start'
        if reason!='PASS' and arms['TTM'] not in ('GAP','CASH'):arms['TTM']='BLOCKED'
        lock(path,dict(arms=arms,guard=reason,at=t.isoformat()))
    plan=json.loads(path.read_text())
    if set(plan['arms'])!=set(ARMS) or datetime.fromisoformat(plan['at'])>t:raise ValueError('Invalid plan')
    result={}
    for arm,route in plan['arms'].items():
        try:
            row=advance(root,t,arm,route,datetime.fromisoformat(plan['at']),desk)
            result[arm]={k:row[k] for k in ('route','state','max_loss','net','reason') if k in row}
        except Exception as e:result[arm]=dict(state='ERROR',reason=type(e).__name__)
    combined=result.get('TTM',{})
    return dict(status=combined.get('reason',plan['guard']) if combined.get('state') in ('BLOCKED','ERROR') else plan['guard'],rows=result)

def metrics(rows):
    outcomes=[r['net'] for r in rows if r['state']=='CLOSED']
    loss=-sum(x for x in outcomes if x<0)
    gain=sum(x for x in outcomes if x>0)
    equity=peak=dd=0
    for x in outcomes:
        equity+=x
        peak=max(peak,equity)
        dd=max(dd,peak-equity)
    return dict(counts=dict(Counter(r['state'] for r in rows)),trades=len(outcomes),
                net=round(equity,2) if outcomes else None,
                win_pct=round(100*sum(x>0 for x in outcomes)/len(outcomes),2) if outcomes else None,
                profit_factor=round(gain/loss,3) if loss else None,
                drawdown=round(dd,2) if outcomes else None)

def research(root,t):
    rows=list(logs(root,t))
    result=dict(dates=len(rows),as_of=t.isoformat(),arms={},paired={},issues=[])
    for arm in ARMS:
        series=[v[arm] for _,v in rows]
        result['arms'][arm]=dict(all=metrics(series),
            first=metrics([v[arm] for d,v in rows if d<'2028-01-01']),
            second=metrics([v[arm] for d,v in rows if d>='2028-01-01']))
        if arm!='TTM':
            pairs=[v['TTM']['net']-v[arm]['net'] for _,v in rows if v[arm]['state']==v['TTM']['state']=='CLOSED']
            result['paired'][arm]=dict(n=len(pairs),mean=round(sum(pairs)/len(pairs),2) if pairs else None)
        for d,v in rows:
            item=v[arm]
            if item['state']=='UNPRICED' or (item['state'] in ('SELECTED','OPEN','UNRESOLVED') and
                (d<str(t.date()) or t.hour*60+t.minute>=699)):
                result['issues'].append(d+' '+arm+' '+item['state'])
    save(root/'lab_review.json',json.dumps(result,allow_nan=False,indent=2))
    return result

def panel(data):
    if not data:return ''
    def e(x):return escape(str(x)) if x is not None else '—'
    html='<section><h2>SPY research · Protected spreads</h2><p>TTM risk check · '+e(data.get('status'))+'</p>'
    html+='<div class="scroll"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in
            ['Book','Route','State','Max loss USD','Net USD','Closed','Drawdown USD'])+'</tr></thead><tbody>'
    hist=data.get('review',{})
    for arm in ARMS:
        row=data.get('rows',{}).get(arm,{})
        totals=hist.get('arms',{}).get(arm,{}).get('all',{})
        html+='<tr>'+''.join('<td>'+e(v)+'</td>' for v in (arm,row.get('route'),row.get('state'),
            row.get('max_loss'),row.get('net'),totals.get('trades'),totals.get('drawdown')))+'</tr>'
    return html+'</tbody></table></div><p>TTM holds at most one spread structure. Other rows are separate experiments. Drawdown uses priced closes only.</p><p>'+e(' · '.join(hist.get('issues',[])[-5:]))+'</p></section>'

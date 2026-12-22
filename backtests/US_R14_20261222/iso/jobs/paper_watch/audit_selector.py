"""Offline selector audit. Never makes a decision or prices a trade."""
import json
from datetime import date,datetime
from pathlib import Path
from books import close,ET
from math import isfinite
from core import ROOT

def summarize(root):
    rows=[]
    for p in sorted(root.glob('regime_????-??-??.json')):
        day=p.stem[7:]
        try:
            decision=json.loads(p.read_text())
            stamp=datetime.fromisoformat(decision['at'])
            if stamp.tzinfo is None:raise ValueError()
            stamp=stamp.astimezone(ET)
            if str(stamp.date())!=day or close(stamp.date())!=960:raise ValueError()
            route=decision['route']
            if decision['status']=='MISSED':
                rows.append((day,'MISSED',None,None))
                continue
            if decision['status']!='LOCKED' or not 631<=stamp.hour*60+stamp.minute<634:raise ValueError()
            target=root/f'regime_result_{day}.json'
            if not target.exists():
                rows.append((day,'UNRESOLVED',None,None))
                continue
            out=json.loads(target.read_text())
            state=out['state']
            if state=='CLOSED':
                net=out['net']
                if route not in ('CALL','PUT') or not isfinite(net):raise ValueError()
                other=out.get('opposite')
                if other is not None and not isfinite(other):raise ValueError()
                rows.append((day,state,net,other))
            elif state in ('SKIPPED','UNPRICED','REPLAY EXCLUDED','INPUT GAP','CASH'):
                rows.append((day,state,None,None))
            else:raise ValueError()
        except (ValueError,KeyError,TypeError,OverflowError,OSError,AttributeError):
            rows.append((day,'INVALID',None,None))
    matched=[a-b for _,_,a,b in rows if b is not None]
    closed=[a for _,_,a,_ in rows if a is not None]
    return dict(days=len(rows),closed=len(closed),matched=len(matched),
                closed_net=round(sum(closed),2) if closed else None,
                average_lift=round(sum(matched)/len(matched),2) if matched else None,
                counts={k:sum(x[1]==k for x in rows) for k in sorted(set(x[1] for x in rows))})

if __name__=='__main__':print(json.dumps(summarize(ROOT),indent=2))

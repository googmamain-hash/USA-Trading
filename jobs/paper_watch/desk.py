"""Read-only reconciliation of existing US paper books. No job imports."""
from collections import Counter
from pathlib import Path
from html import escape
import json
from datetime import date
from books import following

PROJECT = Path("C:/USA Trading")
CRON = Path.home()/"AppData/Local/hermes/cron/jobs.json"

def key(r):
    return r['symbol']+' '+date.fromisoformat(r['date']).isoformat()

def reconcile(state, events):
    pending = {key(x): x for x in state['pending']}
    problems = []
    if len(pending)!=len(state['pending']):
        problems.append('Duplicate pending state')
    active, seen = {}, Counter()
    for r in events:
        k = key(r)
        status = r['status']
        seen[k,status]+=1
        if seen[k,status]>1:
            problems.append('Duplicate '+status+' '+k)
        if status=='pending':
            active[k]=r
        elif status=='closed':
            if k not in active:
                problems.append('No opening event '+k)
            active.pop(k,None)
        else:
            raise ValueError('unknown status')
    for k in sorted(pending.keys() | active.keys()):
        if k not in active:
            problems.append('Missing ledger entry '+k)
        elif k not in pending:
            problems.append('Missing pending state '+k)
        elif pending[k]['entry_close']!=active[k]['entry_close']:
            problems.append('Entry mismatch '+k)
    return problems

def desk(root=PROJECT, cron=CRON):
    out={'books':{},'issues':[], 'jobs':[]}
    for name,field in [('last30','pending'),('pead','open'),('pead500','open')]:
        try:
            state=json.loads((root/'jobs'/f'{name}_state.json').read_text(encoding='utf8'))
            rows=state[field]
            if not isinstance(rows,list): raise ValueError()
            out['books'][name]=[x['symbol'] for x in rows]
            if name=='last30':
                lines=(root/'logs/last30_trades.jsonl').read_text(encoding='utf8').splitlines()
                out['issues'].extend(reconcile(state,[json.loads(x) for x in lines if x.strip()]))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            out['issues'].append(name+' reconciliation unavailable')
    counts=Counter(sym for book in out['books'].values() for sym in set(book))
    out['overlap']=sorted(k for k,v in counts.items() if v>1)
    try:
        for job in json.loads(cron.read_text(encoding='utf8'))['jobs']:
            if not job.get('name','').startswith('USA ') or not job.get('enabled',True):
                continue
            err=str(job.get('last_error','')).lower()
            reason='calendar import error' if '_bootstrap_calendar' in err else 'credit error' if 'insufficient credits' in err else 'timeout' if 'timed out' in err else 'failure'
            if job.get('last_status')=='error':
                out['issues'].append(job['name']+' / '+reason+' / '+str(job.get('last_run_at',''))[:16])
            out['jobs'].append(dict(name=job['name'],direct=bool(job.get('no_agent') and job.get('script'))))
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        out['issues'].append('Scheduler history unavailable')
    return out

def panel(data):
    if not data:return ''
    e=lambda x:escape(str(x))
    books=''.join('<p><b>'+e(k.upper())+'</b> · '+str(len(v))+' pending/open · '+e(', '.join(v) or '—')+'</p>' for k,v in data.get('books',{}).items())
    issues=''.join('<li>'+e(x)+'</li>' for x in data.get('issues',[]))
    jobs=data.get('jobs',[])
    return ('<section><h2>USA Trading · Paper controls</h2>'+books+
            '<p>Shared symbols across books · '+e(', '.join(data.get('overlap',[])) or 'None observed')+
            '</p><p>Direct scripts in scheduler · '+str(sum(x['direct'] for x in jobs))+' of '+str(len(jobs))+
            ' · Read only · Last recorded errors may predate fixes</p><ul>'+issues+'</ul></section>')

if __name__=='__main__':print(json.dumps(desk(),indent=2))

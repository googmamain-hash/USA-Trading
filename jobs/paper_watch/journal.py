"""Read the paper event journal and rebuild CSV views without scoring missing fills."""
from pathlib import Path
from datetime import date,datetime
from functools import lru_cache
import json,os
import pandas as pd
from core import ROOT
from simulator import NAMES,STAGES
from books import ET
COLS='date symbol status reason replay signal entry exit expiry low high buy sell debit max_loss max_gain breakeven credit mid cost fees net delta gamma theta vega stress'.split()
STATS='period symbol attempts closed skipped unpriced unresolved reconstructed gross_avg cost_avg net_avg total_net stress_total win'.split()
@lru_cache(maxsize=4096)
def load(p,stamp):
 return json.loads(p.read_text())
def records(root,t):
 for folder in sorted((root/'paper').glob('????-??-??')):
  d=date.fromisoformat(folder.name)
  if d>t.date():continue
  names={p.name:p for p in folder.glob('*.json')}
  for s in NAMES:
   r=dict(date=str(d),symbol=s,replay=False)
   for step,_ in STAGES:
    p=names.get(f'{s}_{step}.json')
    if p is None:break
    e=load(p,p.stat().st_mtime_ns)
    if datetime.fromisoformat(e['recorded'])>t:break
    r.update(e)
    r['replay']|=e['reconstructed']
    if e['status'] in ('SKIPPED','UNPRICED'):break
   if 'status' not in r:continue
   if r['status']=='CLOSED':r['stress']=r['net']
   elif r['status']=='UNPRICED':r['stress']=-r['max_loss']
   yield {k:r.get(k) for k in COLS}
def export(root,t):
 a=pd.DataFrame(records(root,t),columns=COLS)
 stats=[]
 for symbol,allrows in a.groupby('symbol'):
  for label,b in [('H1',allrows[allrows.date<'2028']),('H2',allrows[allrows.date>='2028']),('pooled',allrows)]:
   if b.empty:continue
   z=b[b.status=='CLOSED']
   stats.append([label,symbol,len(b),len(z),sum(b.status=='SKIPPED'),sum(b.status=='UNPRICED'),sum(b.status.isin(['OPEN','SELECTED'])),sum(b.replay),
    *[pd.to_numeric(z[k]).mean() for k in ('mid','cost','net')],pd.to_numeric(z.net).sum(min_count=1),pd.to_numeric(b.stress).sum(min_count=1),(z.net>0).mean()])
 for name,data in [('execution_journal',a),('execution_summary',pd.DataFrame(stats,columns=STATS))]:
  f=root/(name+'.csv')
  tmp=f.with_suffix('.tmp')
  data.to_csv(tmp,index=False)
  os.replace(tmp,f)
 return len(a)
if __name__=='__main__':print(export(ROOT,datetime.now(ET)),'recorded attempts')

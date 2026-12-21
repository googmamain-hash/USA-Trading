"""One SPY year, observation audit only. No prices synthesized and no strategy P&L."""
from pathlib import Path
import os,sys,json
import pandas as pd,numpy as np
os.chdir(Path(__file__).resolve().parent)
url='https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/main/spy/options_2024.parquet'
file=Path('options_2024.parquet')
cols=['date','symbol','expiration','strike','type','bid','ask']
def download():
 import requests,tempfile
 with tempfile.TemporaryDirectory(dir='.') as td:
  tmp=Path(td)/'data'
  for loc in [url,url.replace('raw.githubusercontent.com','media.githubusercontent.com/media')]:
   with requests.get(loc,stream=True,timeout=(10,90)) as r:
    r.raise_for_status()
    with tmp.open('wb') as out:
     for chunk in r.iter_content(1024*256):
      out.write(chunk)
      if out.tell()>300_000_000:raise ValueError('Unexpected file size')
   with tmp.open('rb') as f:
    valid=f.read(4)==b'PAR1'
   if valid:
    if file.exists():raise FileExistsError(file)
    tmp.rename(file);return
  raise ValueError('Expected Parquet; check mirror path or LFS')
def normalize(q):
 q=q[cols].copy()
 assert q.symbol.notna().all() and set(q.symbol)=={'SPY'}
 for k in ['date','expiration']:
  q[k]=pd.to_datetime(q[k],errors='raise').dt.tz_localize(None).dt.normalize()
 assert q.date.dt.year.between(2008,2025).all() and q.expiration.notna().all()   # Hermes: was hard-coded .eq(2024), blocked multi-year history.py; history.py asserts target year
 q['cp']=q.type.astype(str).str.lower().map({'c':'Call','call':'Call','p':'Put','put':'Put'})
 for k in ['bid','ask','strike']:q[k]=pd.to_numeric(q[k],errors='raise')
 assert q.cp.notna().all() and q.strike.gt(0).all() and np.isfinite(q.strike).all()
 key=['date','expiration','strike','cp']
 if q.duplicated(key).any():raise ValueError('Ambiguous duplicate contract keys')
 q['ok']=(q.bid>0)&(q.ask>=q.bid)&np.isfinite(q.ask)&(q.ask-q.bid<=.1*(q.ask+q.bid)+1e-10)
 return q
def fresh(q,days):
 keys=['date','cp','strike']
 gap=(q.expiration-q.date).dt.days
 def window(lo,hi,key):
  a=q.loc[gap.between(lo,hi),keys+['expiration']]
  return a[a.expiration==a.groupby('date').expiration.transform('min')].rename(columns={'expiration':key})
 a=window(14,21,'front').merge(window(28,45,'back'),on=keys,validate='1:1').merge(days,on='date')
 sign=np.where(a.cp=='Call',1,-1)
 a['error']=(a.strike-a.spot*(1+.03*sign)).abs()
 a=a.sort_values(['error','strike']).drop_duplicates(['date','cp'])
 return a[(a.strike-a.spot)*np.where(a.cp=='Call',1,-1)>0]
def audit(q,a):
 a=a.copy()
 labels=[]
 for dt in ['date','exit']:
  for leg in ['front','back']:
   label=dt+'_'+leg;labels.append(label)
   sub=q[['date','expiration','cp','strike','ok']].rename(columns={'date':dt,'expiration':leg,'ok':label})
   a=a.merge(sub,on=[dt,leg,'cp','strike'],how='left',validate='m:1')
 a['entry']=a.date_front.eq(True)&a.date_back.eq(True)
 a['priced']=a.entry&a.exit_front.eq(True)&a.exit_back.eq(True)
 a['observed']=a[labels].notna().all(axis=1)
 assert not a.duplicated(['date','cp']).any()
 g=a.groupby('date')[['entry','priced','observed']].sum()
 return a,{'both_sides':int((a.groupby('date').size()==2).sum()),**{k:int(g[k].eq(2).sum()) for k in g}}
def run():
 if '--fetch' in sys.argv and not file.exists():download()
 q=normalize(pd.read_parquet(file,columns=cols))
 days=pd.read_csv('dates.csv',parse_dates=['date','exit'])
 old=pd.read_csv('original.csv',parse_dates=['date','exit','front','back']).rename(columns={'call_put':'cp'})
 stats={'rows':len(q),'unique_dates':q.date.nunique(),'bad_quotes':int((~q.ok).sum()),'planned_sessions':len(days),'original_targets':old.date.nunique()}
 for name,a in [('original',old),('fresh',fresh(q,days))]:
  detail,stats[name]=audit(q,a)
  detail.to_csv(name+'_audit.csv',index=False)
 Path('pilot_result.json').write_text(json.dumps(stats,indent=2))
 print(stats)
if __name__=='__main__':run()


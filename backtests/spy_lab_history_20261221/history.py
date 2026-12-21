"""Independent annual coverage checks. No P&L, orders or account access."""
import argparse,pandas as pd,numpy as np,sys,shutil,gc
from pathlib import Path
import pilot
ap=argparse.ArgumentParser()
ap.add_argument('years',type=int,nargs='+',choices=range(2020,2026))
ap.add_argument('--fetch',action='store_true')
args=ap.parse_args()
days=pd.read_csv('windows.csv',parse_dates=['date','exit','prev'])
url=pilot.url
def run(yr):
 file=Path(f'options_{yr}.parquet')
 if yr==2024 and not file.exists():
  file=Path('C:/USA Trading/backtests/spy_2024_pilot_20261220/options_2024.parquet')
 if not file.exists() and args.fetch and yr!=2024:
  pilot.file=file;pilot.url=url.replace('2024',str(yr));pilot.download()
 if not file.is_file():raise FileNotFoundError(file)
 x=pd.read_parquet(file,columns=pilot.cols+['contract_id','bid_size','ask_size'])
 q=pilot.normalize(x)
 assert q.date.dt.year.eq(yr).all()
 q['sizeok']=x.bid_size.ge(1)&x.ask_size.ge(1)
 q['id']=x.contract_id
 del x
 ds=days[days.date.dt.year==yr].copy()
 ds.loc[ds.prev.dt.year!=yr,'prev']=pd.NaT
 a=pilot.fresh(q,ds.dropna(subset=['spot']))
 m,b=pilot.audit(q,a)
 ix=q.set_index(['date','cp','strike','expiration']).sort_index()
 for term in ['front','back']:
  for dt in ['date','exit','prev']:
   key=pd.MultiIndex.from_arrays([m[dt],m.cp,m.strike,m[term]])
   p=ix.reindex(key)
   for col in ['id','bid','ask','sizeok']:
    m[term+'_'+dt+'_'+col]=p[col].to_numpy()
  use=m[term+'_exit_id'].notna()
  assert (m.loc[use,term+'_date_id']==m.loc[use,term+'_exit_id']).all()
 m['previous_valid']=True
 for leg in ['front','back']:
  m['previous_valid']&=(m[leg+'_prev_bid']>0)&(m[leg+'_prev_ask']>=m[leg+'_prev_bid'])
 b.update(year=yr,rows=len(q),windows=len(ds),missing_anchor=int(ds.spot.isna().sum()),entry_and_prior=int(((m.entry&m.previous_valid).groupby(m.date).sum()==2).sum()))
 if yr==2024:assert b['priced']==135 and b['entry']==227 and b['observed']==247
 m.sort_values(['date','cp']).to_csv(f'coverage_{yr}.csv',index=False)
 print(b,flush=True)
 return b
results=[]
for yr in args.years:
 results.append(run(yr));gc.collect()
pd.DataFrame(results).to_csv('coverage_'+'_'.join(map(str,args.years))+('_summary.csv'),index=False)

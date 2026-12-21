"""Offline shadow scoring of completed paper returns. Never sends orders or updates a live book."""
from pathlib import Path
import pandas as pd,numpy as np,os,sys
os.chdir(Path(__file__).resolve().parent)
def score(x):
 if not x.index.is_unique or not x.index.is_monotonic_increasing or x.index.hasnans:raise ValueError('Dates must be unique and chronological')
 if not np.isfinite(x).all() or (x<=-1).any():raise ValueError('Require finite decimal returns above -1')
 w=(.12/(np.sqrt(252)*x.rolling(20).std().shift(2))).clip(upper=1).dropna()
 df=pd.DataFrame({'raw':x.loc[w.index],'weight':w})
 for k,z in [('dynamic',w),('fixed75',w*0+.75),('full',w*0+1)]:
  df[k]=df.raw*z-.0001*z.diff().abs().fillna(z)
 return df
if '--test' in sys.argv:
 x=pd.read_csv('book.csv',parse_dates=['date']).set_index('date').combined_ret.iloc[1:]
 v=score(x)
 ref=pd.read_csv('prior_sizing.csv',parse_dates=['date']).set_index('date')
 assert v.index.equals(ref.index)
 for k in ['dynamic','full','fixed75']:
  v.loc[v.index[-1],k]-=.0001*{'dynamic':v.weight.iloc[-1],'full':1,'fixed75':.75}[k]
  np.testing.assert_allclose(v[k],ref[k],atol=1e-10)
 print('Matched three prior simulations over',len(v),'sessions after final liquidation')
else:
 a=pd.read_csv('paper_input.csv',parse_dates=['date'])
 if a.empty:print('No forward records. No shadow results produced.');sys.exit()
 if not pd.api.types.is_datetime64_any_dtype(a.date) or not a.date.dt.normalize().eq(a.date).all() or (a.date<=pd.Timestamp('2026-12-20')).any() or (a.date.dt.dayofweek>4).any():raise ValueError('Expected forward session dates')
 if not a.source.eq('paper').all() or a.record_ref.fillna('').str.strip().eq('').any():raise ValueError('Require paper provenance')
 if len(a)<22:print('Warmup only. Need 22 complete consecutive session records.');sys.exit()
 score(a.set_index('date').combined_ret).to_csv('shadow_results.csv')

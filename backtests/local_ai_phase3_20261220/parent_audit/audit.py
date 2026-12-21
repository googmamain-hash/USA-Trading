"""Offline coverage audit. No trade prices imputed, no P&L."""
from pathlib import Path
import pandas as pd,numpy as np
root=Path('C:/USA Trading/backtests/local_ai_phase3_20261220')
dest=Path(__file__).parent
pilot=pd.read_csv(root/'pilot.csv')
grid=np.arange(580,941,30)
rows=[]
def read(f,day):
 d=pd.read_parquet(f)
 ts=d.time.dt.tz_convert('America/New_York')
 assert (ts.dt.second==0).all()
 return d.assign(minute=ts.dt.hour*60+ts.dt.minute).loc[ts.dt.strftime('%Y-%m-%d')==day]
for i,p in pilot.iterrows():
 for role,day,expiry in [('event',p.date,p.expiry),('control',p.control,p.ctrl_expiry)]:
  stem=f'{p.symbol}_{day}_{expiry}'
  path=root/'raw'/stem
  spot=read(path/'spot.parquet',day).set_index('minute').open
  assert (spot.loc[grid]>0).all()
  c=pd.read_csv(path/'contracts.csv')
  c=c[(c.multiplier==100)&(c.standard==1)&(c.listed_at_entry==1)&(c.expiry==expiry)]
  k=min(c.strike.unique(),key=lambda x:(abs(x-spot[580]),x))
  legs=c[c.strike==k].set_index('side').symbol
  assert len(legs)==2 and set(legs.index)=={'C','P'}
  b=read(path/'bars.parquet',day)
  b=b[(b.open>0)&(b.volume>0)]
  assert set(b.symbol)<=set(legs)
  mins=[np.sort(b.minute[b.symbol==legs[t]].unique()) for t in 'CP']
  exact=np.isin(grid,np.intersect1d(*mins))
  record=dict(stem=stem,pair=i,role=role,half=p.half,strike=k,spot=spot[580],bracket=c.strike.min()<=spot[580]<=c.strike.max(),entry=int(exact[0]),exit=int(exact[-1]),endpoints=int(exact[0]&exact[-1]),checkpoints=exact.sum(),both_legs=int(all(map(len,mins))))
  for w in [1,5,15]:
   # Only completed bars before each timestamp. Presence diagnostic, no fills.
   avail=np.array([all(((x>=t-w)&(x<t)).any() for x in mins) for t in grid])
   record[f'prior{w}']=avail.sum()
   record[f'ends{w}']=int(avail[0] and avail[-1])
  rows.append(record)
df=pd.DataFrame(rows)
check=pd.read_csv(root/'pilot_status.csv')
assert len(df.merge(check,on=['stem','role','half','strike','checkpoints','endpoints'],validate='1:1'))==38
df.to_csv(dest/'audit.csv',index=False)
for label,f in [('H1',df[df.half=='H1']),('H2',df[df.half=='H2']),('all',df)]:
 print(label,len(f),f[['both_legs','entry','exit','endpoints','checkpoints']].sum().to_dict(), 'zero',sum(f.checkpoints==0))
 for field,ends in [('checkpoints','endpoints'),('prior1','ends1'),('prior5','ends5'),('prior15','ends15')]:
  print(field,'checks',f[field].sum(),'end pairs',f.groupby('pair')[ends].min().sum(),'complete sessions',sum(f[field]==13),'full pairs',sum(f.groupby('pair')[field].min()==13))
print(df.groupby('role')[['entry','exit','endpoints','checkpoints']].sum())
print(df[~df.bracket][['stem','spot','strike']])
print(df.groupby(df.stem.str.split('_').str[0]).checkpoints.sum())

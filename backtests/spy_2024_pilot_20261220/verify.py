import os
from pathlib import Path
import pandas as pd,numpy as np
os.chdir(Path(__file__).resolve().parent)
import pilot
a=pd.read_csv('events.csv',parse_dates=['D','date'])
cal=pd.read_csv('spy.csv',parse_dates=['date']).date
assert (a.D.map(pd.Series(cal.shift(-1).values,index=cal))==a.date).all()
t=pd.to_datetime(a.datetime,format='mixed',utc=True).dt.tz_convert('America/New_York').dt.tz_localize(None)
assert ((t.dt.hour>=16)|(t.dt.hour*60+t.dt.minute<570)).all()
assert (t.dt.normalize().where(t.dt.hour<16,t.dt.normalize().map(pd.Series(cal.shift(-1).values,index=cal)))==a.D).all()
d=pd.read_csv('daily.csv',index_col='date',parse_dates=['date'])
checks={}
for row in a.itertuples():
 rise=row.reaction_close>row.prev
 beat=row.eps_rep>row.eps_est
 if beat==rise:continue
 x=checks.setdefault(row.date,[[],[]])
 x[int(rise)].append(10000*(row.exit-row.entry)/row.entry)
for dt,row in d.iterrows():
 l,s=checks.get(dt,[[],[]])
 if l and s:assert abs(row.signal-(sum(l)/len(l)-sum(s)/len(s))/2+2+150/360)<1e-7
 else:assert pd.isna(row.signal)
print('Verified release times, dates and',d.signal.count(),'basket returns')
# Isolated synthetic unit tests: never write fabricated quotes to the research inputs.
rows=[[day,'SPY',expiry,k,cp,1,1.1] for day in ['2024-01-02','2024-01-09'] for expiry in ['2024-01-19','2024-02-02'] for k,cp in [(97,'put'),(103,'call')]]
q=pilot.normalize(pd.DataFrame(rows,columns=pilot.cols))
days=pd.DataFrame({'date':[pd.Timestamp('2024-01-02')],'exit':[pd.Timestamp('2024-01-09')],'spot':[100.]})
target=pilot.fresh(q,days)
assert pilot.audit(q,target)[1]['priced']==1
assert pilot.audit(q.iloc[:-1],target)[1]['priced']==0
q.loc[7,'strike']=104
assert pilot.audit(q,target)[1]['priced']==0
q.loc[7,'strike']=103;q.loc[7,'ask']=.99
assert pilot.audit(pilot.normalize(q),target)[1]['priced']==0
print('Synthetic contract-matching checks passed: full, missing, substituted, crossed')

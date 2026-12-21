import pandas as pd,numpy as np,os,sys,json
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
q=pd.read_csv('quotes.csv')
a=pd.read_csv('ledger.csv').set_index('date')
c=sorted(set(q.date)|set(q.exit))
assert len(c)==252
assert json.loads(Path('hermes.json').read_text())==json.loads(Path('pilot_result.json').read_text())
for dt,g in q.groupby('date'):
 r=a.loc[dt]
 assert c.index(r.exit)-c.index(dt)==5
 assert len(g)==4 and g.date_contract_id.nunique()==4
 assert set(g.cp)=={'Put','Call'} and (g.groupby('cp').strike.nunique()==1).all()
 assert (g.date_contract_id==g.exit_contract_id).all()
 assert g.prev_contract_id.dropna().isin(g.date_contract_id).all()
 entry=0;exitval=0;valid=True
 for row in g.itertuples():
  assert row.date_contract_id=='SPY'+row.expiration[2:].replace('-','')+row.cp[0]+str(round(row.strike*1000)).zfill(8)
  valid&=(row.date_bid>0 and row.date_bid<=row.date_ask and 2*(row.date_ask-row.date_bid)<=.20*(row.date_bid+row.date_ask)+1e-9 and min(row.date_bid_size,row.date_ask_size)>0)
  if row.term=='front':
   entry-=row.date_bid;exitval-=row.exit_ask
   if r.eligible:assert row.exit_ask>0 and row.exit_ask_size>0
  else:
   entry+=row.date_ask;exitval+=row.exit_bid
   if r.eligible:assert row.exit_bid>0 and row.exit_bid_size>0
 assert r.eligible==(valid and entry>0)
 if r.eligible:
  assert abs((exitval-entry)*100-8-4*.64-r.net)<1e-7
  assert abs(r.Call+r.Put-r.net)<1e-7
  assert abs(r.mid-r.spread_cost-10.56-r.net)<1e-7
print('Verified all identities, dates, eligibility, required sides, fees and cash flows')
z=a[a.eligible&~a.cross]
print(z.groupby('priced').net.agg(['size','mean','sum']))
print('net total',round(z.net.sum(),2),'component correlation',z.Call.corr(z.Put),'wins',sum(z.net>0))
print('prior rows',q[q.date.isin(z.index)].groupby(['cp','term']).prev_bid.count())
if '--raw' in sys.argv:
 raw=pd.read_parquet('C:/USA Trading/backtests/spy_2024_pilot_20261220/options_2024.parquet',columns=['contract_id','date','bid','ask','bid_size','ask_size','expiration'])
 for label in ['date','exit','prev']:
  req=q[['date_contract_id',label]].copy()
  req.columns=['contract_id','date']
  m=req.merge(raw,on=['contract_id','date'],how='left',validate='m:1')
  for col in ['bid','ask','bid_size','ask_size']:
   np.testing.assert_allclose(m[col],q[label+'_'+col],equal_nan=True)
  print('raw matches',label,m.bid.count())
 available=set(zip(raw.date,raw.expiration))
 f=q[(q.term=='front')&q.date.isin(z.index)&q.prev.notna()&q.prev_bid.isna()]
 print('front missing on prior day, rows',len(f),'of which expiry absent',sum((r.prev,r.expiration) not in available for r in f.itertuples()))

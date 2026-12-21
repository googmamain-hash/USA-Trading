import pandas as pd,numpy as np,sys,json
from pathlib import Path
import pilot
src=Path('C:/USA Trading/backtests/spy_2024_pilot_20261220/options_2024.parquet')
if '--build' in sys.argv:
 pilot.file=src
 pilot.run()
 assert json.loads(Path('hermes.json').read_text())==json.loads(Path('pilot_result.json').read_text())
 raw=pd.read_parquet(src,columns=['date','type','strike','expiration','bid','ask','bid_size','ask_size','contract_id'])
 raw['cp']=raw.type.str.title()
 ix=raw.set_index(['date','cp','strike','expiration']).sort_index()
 a=pd.read_csv('fresh_audit.csv')
 cal=sorted(set(a.date)|set(a.exit))
 assert len(cal)==252
 a['prev']=a.date.map(dict(zip(cal[1:],cal)))
 rows=[]
 for r in a.itertuples():
  for side in ['front','back']:
   exp=getattr(r,side)
   result=dict(date=r.date,exit=r.exit,prev=r.prev,cp=r.cp,strike=r.strike,spot=r.spot,term=side,expiration=exp,priced=r.priced)
   for label in ['prev','date','exit']:
    key=(getattr(r,label),r.cp,r.strike,exp)
    if key not in ix.index:
     assert label=='prev';continue
    v=ix.loc[key]
    for col in ['bid','ask','bid_size','ask_size','contract_id']:
     result[label+'_'+col]=v[col]
   rows.append(result)
 pd.DataFrame(rows).sort_values(['date','cp','term']).to_csv('quotes.csv',index=False)
 print('raw dates outside sessions',sorted(set(raw.date)-set(cal)))
q=pd.read_csv('quotes.csv')
cal=sorted(set(q.date)|set(q.exit))
assert (q.date_contract_id==q.exit_contract_id).all()
assert q.groupby('date').size().eq(4).all()
front=q.term=='front'
q['ok']=(q.date_bid>0)&(q.date_ask>=q.date_bid)&(q.date_ask-q.date_bid<=.1*(q.date_ask+q.date_bid)+1e-10)&(q.date_bid_size>=1)&(q.date_ask_size>=1)
q['prevok']=(q.prev_bid>0)&(q.prev_ask>=q.prev_bid)
q['zero']=~front&q.exit_bid.eq(0)
q['exitok']=(q.exit_ask>=q.exit_bid)&(q.exit_bid>=0)&(q.exit_ask>0)&(front|(q.exit_bid>0))&np.where(front,q.exit_ask_size>=1,q.exit_bid_size>=1)
q['debit']=np.where(front,-q.date_bid,q.date_ask)
q['value']=np.where(front,-q.exit_ask,q.exit_bid)
q['mid']=np.where(front,-50,50)*(q.exit_bid+q.exit_ask-q.date_bid-q.date_ask)
q['net']=100*(q.value-q.debit)-2.64
q['prior_mid']=(q.prev_bid+q.prev_ask)/2
g=q.groupby('date')
a=g[['debit','value','mid','net']].sum().join(g[['ok','priced','prevok','exitok']].all())
a['exit']=g.exit.first()
a['zero']=g.zero.any()
a['eligible']=a.ok&(a.debit>0)
a['cross']=(a.index<'2024-07')&(a.exit>='2024-07')
a['ratio']=(q[front].groupby('date').prior_mid.sum()/q[~front].groupby('date').prior_mid.sum()).where(a.prevok)
a['signal']=a.ratio>=.5
a['opposite']=a.ratio<=1/3
a=a.join(q.groupby(['date','cp']).net.sum().unstack())
a['spread_cost']=a.mid-a.net-10.56
assert (q.exitok|q.zero|~q.date.isin(a[a.eligible].index)).all()
a.loc[~a.eligible,['net','Call','Put','mid','spread_cost']]=np.nan
a.to_csv('ledger.csv')
print('entries',a.eligible.sum(),'split exclusions',(a.eligible&a.cross).sum(),'unresolved',(a.eligible&~a.exitok).sum())
def est(y):
 u=(y-y.mean()).reindex(cal,fill_value=0)/max(len(y),1)
 return y.mean(),u
def t(m,u):
 v=u.dot(u)+2*sum((1-i/6)*u.dot(u.shift(i,fill_value=0)) for i in range(1,6))
 return m/np.sqrt(v) if v>0 else np.nan
s=[]
z=a[a.eligible&~a.cross]
for h,f in [('H1',z[z.index<'2024-07']),('H2',z[z.index>='2024-07']),('all',z)]:
 y,v=est(f.net)
 for k,r in [('base',f),('prior',f[f.prevok]),('signal',f[f.signal]),('opposite',f[f.opposite]),('tight_only',f[f.priced]),('confirmed',f[f.exitok])]:
  x,u=est(r.net)
  s.append([h,k,len(r),r.exitok.sum(),x,t(x,u),x-y,t(x-y,u-v),r.mid.mean(),r.spread_cost.mean(),r.Call.mean(),r.Put.mean(),((r.Call<0)&(r.Put<0)).mean(),(r.net>0).mean(),r.net.min(),r.net.max()])
tab=pd.DataFrame(s,columns='half arm n priced net t lift lift_t mid spread call put both_red win worst best'.split())
tab.to_csv('results.csv',index=False)
print(tab.round(2).to_string(index=False))


conditional=[]
for h,f in [('H1',z[z.index<'2024-07']),('H2',z[z.index>='2024-07']),('all',z)]:
 base=f.net[f.prevok];sig=f.net[f.signal]
 b0,b1=est(base);s0,s1=est(sig)
 conditional.append([h,len(base),len(sig),b0,s0,s0-b0,t(s0-b0,s1-b1)])
pd.DataFrame(conditional,columns='period observable signals baseline candidate lift lift_t'.split()).to_csv('conditional.csv',index=False)

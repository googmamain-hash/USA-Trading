from pathlib import Path
import pandas as p,numpy as n
from pathlib import Path
import pandas as p,numpy as n
out=Path(__file__).resolve().parent
root=out.parent/'dolt_work'
def read(k,dates):return p.read_csv(root/(k+'.csv'),parse_dates=dates)
s=read('ohlcv',['date']).pivot(index='date',columns='act_symbol',values='close').sort_index()
ref=p.read_parquet('C:/USA Trading/data/underlying_daily_long.parquet').query("symbol=='SPY'").set_index('date').sort_index().loc['2019-10-01':'2026-12-18']
s=s.reindex(p.DatetimeIndex(ref.index,name='date'))
assert s.shape[1]==30 and str(s.index[-1])[:10]=='2026-12-18'
def corporate(name,col):
 a=read(name,['ex_date'])
 return a.groupby(['ex_date','act_symbol'])[col].sum().unstack().reindex_like(s).fillna(0)
div=corporate('dividend','amount').cumsum()
bad=(corporate('split','to_factor')>0)|(s.pct_change(fill_method=None).abs()>.35)
valid=(bad.rolling(26).sum().shift(-6)==0)&(s.rolling(27).count().shift(-6)==27)
hv=n.log(s).diff().rolling(20).std()*n.sqrt(252)
date=s.index.to_series()
entry=date.shift(-1);end=date.shift(-6)
key=['date','act_symbol']
q=read('daily',['date','expiration'])
print('raw',len(q),q.date.nunique(),q.act_symbol.nunique(),(q.bid>q.ask).sum(),(q.bid<=0).sum(),q.date.min(),q.date.max(),flush=True)
assert not q.duplicated(key+['expiration','strike','call_put']).any()
q=q[q.date.isin(s.index)].copy()
q['gap']=(q.expiration-q.date).dt.days
q['ok']=(q.bid>0)&(q.ask>=q.bid)
q['tight']=q.ok&(2*(q.ask-q.bid)<=.2*(q.ask+q.bid))

def tstat(f,k,b=None):
 def est(m):
  z=f.net.where(m).dropna()
  if len(z)<2:return n.nan,p.Series(0.,index=s.index)
  return z.mean(),(z-z.mean()).groupby(level=0).sum().reindex(s.index,fill_value=0)/len(z)
 avg,u=est(k)
 if b is not None:
  other,v=est(b);avg-=other;u-=v
 v=u.dot(u)+2*sum((1-j/26)*u.dot(u.shift(j,fill_value=0)) for j in range(1,26))
 return round(float(avg),3),round(float(avg/n.sqrt(v)),3) if v>0 else None

# Independent rejoin on all five explicit fields
for name,legs in [('convexity',['Call','Put']),('callspread',['Call','Call'])]:
 a=p.read_csv(out/(name+'.csv'),parse_dates=['date','entry','exit','expiry']).query('opened and signal').copy()
 for i,leg in enumerate(legs,1):
  sub=q[q.call_put==leg][['date','expiration','act_symbol','strike','ok','bid','ask']].rename(columns={'date':'exit','expiration':'expiry','strike':'strike'+str(i),'ok':'ok'+str(i),'bid':'bid'+str(i),'ask':'ask'+str(i)})
  a=a.merge(sub,how='left',validate='m:1')
 print(name,len(a),'exit both present',a.bid1.notna().mul(a.bid2.notna()).sum())
 assert (a.closed==(a.ok1.eq(True)&a.ok2.eq(True))).all()
sector=[x for x in s if x.startswith('XL')]
assert len(sector)==11
adj=s[sector].copy()
for sym in sector:
 for day,ratio in (s[sym].shift()/s[sym]).dropna().items():
  if abs(1/ratio-1)>.35:
   assert ratio>1.5
   adj.loc[adj.index<day,sym]/=round(ratio)
ma=adj.rolling(50).mean()
breadth=(adj<ma).sum(axis=1).where(ma.notna().all(axis=1))
res=s.pct_change(fill_method=None).sub(s.SPY.pct_change(fill_method=None),axis=0)
ratio=(res.rolling(5).std()/res.rolling(60).std()).where(bad.rolling(60).sum()==0)
q=q[q.gap.between(14,28)].copy()
q['entry']=q.date
q.date=q.entry.map(date.shift())
q['spot']=s.stack().reindex(p.MultiIndex.from_frame(q[key])).values
q=q.dropna(subset=['spot'])
q=q[q.expiration==q.groupby(key).expiration.transform('min')]
q['dist']=(q.strike-q.spot*n.where(q.act_symbol.isin(sector+['DIA','SPY']),.97,1)).abs()
q=q.sort_values(['dist','strike'])
q=q[q.strike==q.groupby(key).strike.transform('first')]
def grab(arr,d,f):
 return arr.stack().reindex(p.MultiIndex.from_arrays([f[d],f.act_symbol])).values
for name,etf in [('breadth_put',True),('lull',False)]:
 z=q[q.act_symbol.isin(sector+['SPY','DIA'])==etf]
 w=z[z.call_put=='Put'].copy()
 if not etf:
  w=w.merge(z[z.call_put=='Call'][key+['strike','expiration','tight','ask']],on=key+['strike','expiration'],suffixes=['','2'],validate='1:1')
  w.tight=w.tight&w.tight2
  w.ask+=w.ask2
 w=w[(w.date.dt.year>=2020)&(w.expiration<=s.index[-1])&((w.date.dt.year<2023)==(w.expiration.dt.year<2023))].copy()
 w['score']=w.date.map(breadth) if etf else grab(ratio,'date',w)
 w=w.dropna(subset=['score'])
 w['signal']=w.score>=8 if etf else w.score<=.5
 w['opp']=w.score<=3 if etf else w.score>=1.5
 w['settle']=grab(s,'expiration',w)
 count=(bad|s.isna()).cumsum()
 clean=grab(count,'expiration',w)==grab(count,'date',w)
 value=(w.strike-w.settle).clip(lower=0) if etf else (w.strike-w.settle).abs()
 w['net']=(100*(value-w.ask)-(1 if etf else 2)*1.64-.01*w.settle*(value>0)).where(clean&w.tight)
 w=w.set_index(key).sort_index()
 assert w.index.is_unique
 w.to_csv(out/(name+'.csv'))
 for label,g in [('H1',w[w.index.get_level_values(0).year<2023]),('H2',w[w.index.get_level_values(0).year>=2023]),('all',w)]:
  k=g.signal;b=g.score.notna()
  v=g[k].dropna(subset=['net'])
  dd=v.groupby('expiration').net.sum().cumsum()
  print(name,label,'base',g.net.count(),tstat(g,b),'opp',g.net[g.opp].count(),tstat(g,g.opp),'candidate/quoted/usable',k.sum(),g.tight[k].sum(),len(v),'net',tstat(g,k),'lift',tstat(g,k,b),'unique dates',v.index.get_level_values(0).nunique(),'dd',round((dd.cummax().clip(lower=0)-dd).max(),2),'win',round((v.net>0).mean(),3))

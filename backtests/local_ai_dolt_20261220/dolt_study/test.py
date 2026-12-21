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
q['id']=q.call_put.eq('Put').astype(int)
q['mid']=(q.ask+q.bid)/2
q['code']=q.act_symbol.astype('category').cat.codes.astype('int64')
def ids(t,d):
 return (((d.astype('int64')*64+t.code)*128+t.gap)*2+t.id)*10000000+(t.strike*100).round().astype('int64')
q['day']=(q.date-p.Timestamp('2019-01-01')).dt.days
q['uid']=ids(q,q.day)
assert q.uid.is_unique
quotes=q.set_index('uid')[['bid','ask','ok','tight','mid']]
exp=q[q.gap>=21].drop_duplicates(key+['expiration']).copy()
exp['dist']=(exp.gap-30).abs()
exp=exp.sort_values(['dist','expiration']).drop_duplicates(key)
t=q.merge(exp[key+['expiration']],on=key+['expiration'])
del q
t=t.merge(s.stack().rename('spot').reset_index(),on=key)
t=t.sort_values('strike')
def choose(type_,target):
 z=t[t.call_put==type_].copy()
 z['dist']=(z.strike-z.spot).abs() if target is None else (z.delta-target).abs()
 z=z.dropna(subset=['dist']).sort_values(['dist','strike']).drop_duplicates(key).set_index(key).sort_index()
 z['good']=z.tight & (z.vol>0) & ((z.dist<=.05) if target is not None else True)
 for name,ds in [('e',entry),('x',end)]:
  days=(z.index.get_level_values(0).map(ds)-z.index.get_level_values(0)).days.fillna(0)
  h=z.copy();h.gap-=days
  v=quotes.reindex(ids(h,z.day+days).values)
  for col in v.columns:z[name+col]=v[col].values
 return z
c=choose('Call',None);put=choose('Put',None);hi=choose('Call',.25);wing=choose('Call',.10);lo=choose('Put',-.25)
ix=c.index
put,hi,wing,lo=[j.reindex(ix) for j in (put,hi,wing,lo)]
dt=ix.get_level_values(0)
def take(df):return df.stack().reindex(ix)
base=p.DataFrame(index=ix)
base['entry']=dt.map(entry);base['exit']=dt.map(end)
base['expiry']=c.expiration
base['half']=n.where(dt.year<2023,'H1','H2')
eligible=take(valid).eq(True)&(dt.year>=2020)&(base.exit.dt.year.lt(2023)==(dt.year<2023))&base.exit.notna()
def tstat(f,k,b=None):
 def est(m):
  z=f.net.where(m).dropna()
  if len(z)<2:return n.nan,p.Series(0.,index=s.index)
  return z.mean(),(z-z.mean()).groupby(level=0).sum().reindex(s.index,fill_value=0)/len(z)
 avg,u=est(k)
 if b is not None:
  other,v=est(b);avg-=other;u-=v
 v=u.dot(u)+2*sum((1-j/11)*u.dot(u.shift(j,fill_value=0)) for j in range(1,11))
 return round(float(avg),3),round(float(avg/n.sqrt(v)),3) if v>0 else None
def report(name,x,good,signal,opp,opened,closed,pnl,mid,k1,k2):
 f=base.assign(score=x,signal=signal,opp=opp,opened=opened,closed=opened&closed,net=pnl.where(opened&closed),mid=mid.where(opened&closed),strike1=k1,strike2=k2)[eligible&good&x.notna()].copy()
 f.to_csv(out/(name+'.csv'))
 for label,g in [('H1',f[f.half=='H1']),('H2',f[f.half=='H2']),('all',f)]:
  b=g.score.notna();k=g.signal
  print(name,label,'base',g.net.count(),tstat(g,b),'opp',g.net[g.opp].count(),tstat(g,g.opp),'sig/entry/exit',k.sum(),g.opened[k].sum(),g.net[k].count(),'net',tstat(g,k),'lift',tstat(g,k,b),'mid',round(g.mid[k].mean(),2),flush=True)
def opt(name,a,b,long2,score,good,signal,opp):
 sign=1 if long2 else -1
 # first leg always long
 cost=a.eask+sign*(b.eask if long2 else b.ebid)
 received=a.xbid+sign*(b.xbid if long2 else b.xask)
 opened=a.etight.eq(True)&b.etight.eq(True)
 if not long2:opened&=(cost<0)&(-cost<a.strike-b.strike)
 closed=a.xok.eq(True)&b.xok.eq(True)
 report(name,score,good,signal,opp,opened,closed,100*(received-cost)-5.28,100*(a.xmid-a.emid+sign*(b.xmid-b.emid))-5.28,a.strike,b.strike)
v=(c.vol+put.vol)/2/take(hv).replace(0,n.nan)
opt('convexity',c,put,True,v,c.good&put.good.eq(True)&(put.strike==c.strike),v<=.8,v>=1.2)
x=hi.vol-c.vol
opt('callspread',wing,hi,False,x,c.good&hi.good.eq(True)&wing.good.eq(True)&(hi.strike>c.spot)&(wing.strike>hi.strike),x>=.02,x<=-.02)
x=lo.vol-hi.vol
ret=(s.shift(-6)-s.shift(-1)+div.shift(-6)-div.shift(-1))/s.shift(-1)
gross=5000*take(ret.rsub(ret.SPY,axis=0))
pnl=gross-2-150*(base.exit-base.entry).dt.days/365
names='AAPL AMD AMZN AVGO GOOGL META MSFT MU NVDA TSLA'.split()
report('skew',x,ix.get_level_values(1).isin(names)&lo.good.eq(True)&hi.good.eq(True)&(lo.strike<c.spot)&(hi.strike>c.spot),x>=.06,x<=.02,pnl.notna(),pnl.notna(),pnl,pnl,lo.strike,hi.strike)

from pathlib import Path
import pandas as p,numpy as n
from scipy.special import ndtr
root=Path(r'C:\USA Trading\data')
out=Path(__file__).parent
def read(f,**kw):return p.read_parquet(root/(f+'.parquet'),**kw)
d=read('underlying_daily_long')
d.date=p.to_datetime(d.date)
c=d.pivot(index='date',columns='symbol',values='close').sort_index().loc[:'2026-12-16']
v=d.pivot(index='date',columns='symbol',values='volume').reindex(c.index)
r=c.pct_change(fill_method=None)
names=c.columns.drop('SPY')
idx=c.index
prev=idx.to_series().shift()
half=p.to_datetime('2017-07-03 2017-11-24 2018-07-03 2018-11-23 2018-12-24 2019-07-03 2019-11-29 2019-12-24 2020-11-27 2020-12-24 2021-11-26 2022-11-25 2023-07-03 2023-11-24 2024-07-03 2024-11-29 2024-12-24 2025-07-03 2025-11-28 2025-12-24 2026-11-27'.split())
def valid(split):
 return (prev.dt.year>=2017)&((prev.dt.year<split)==(idx.year<split))&~idx.isin(half)
def bars(sym,mins):
 a=read('lse/'+sym+'_1m',columns=['time','open'])
 t=a.time.dt.tz_convert('America/New_York').dt.tz_localize(None)
 m=t.dt.hour*60+t.dt.minute
 sel=m.isin(mins)
 return p.DataFrame(dict(day=t[sel].dt.normalize(),minute=m[sel],price=a.open[sel])).pivot(index='day',columns='minute',values='price').reindex(index=idx,columns=mins)
def stat(f,k,ref=None):
 def ratio(x):
  x=x.dropna()
  mu=x.mean()
  return mu,(x-mu).groupby(level=0).sum().reindex(idx,fill_value=0)/len(x)
 mu,z=ratio(f[k])
 if ref:
  b,w=ratio(f[ref]);mu-=b;z-=w
 se=n.sqrt(z.dot(z)+2*sum((1-i/6)*z.dot(z.shift(i,fill_value=0)) for i in range(1,6)))
 return round(mu,3),round(mu/se,3) if se else None
def parts(f,split):
 return [f[f.index.year<split],f[f.index.year>=split],f]
def ret(sym):
 a=bars(sym,[575,955]);return a[955]/a[575]-1
s,q=ret('SPY'),ret('QQQ')
down=r.SPY.shift()<0
up=(r[names]>0).sum(axis=1).shift()
pair=(q-s)/2
ok=valid(2022)&r.shift().notna().all(axis=1)
pair=pair.where(ok)
beta=pair.rolling(60).cov(s)/s.rolling(60).var()
# use last 60 valid pairs
b=p.DataFrame({'pair':pair,'spy':s}).dropna()
beta=(b.pair.rolling(60).cov(b.spy)/b.spy.rolling(60).var()).shift().reindex(idx)
net=pair*10000-2
a=p.DataFrame(dict(base=net,down=net[down],signal=net[down&(up<=2)],opposite=net[down&(up>=5)],beta=beta,up=up,spy=s,qqq=q))[ok]
print('ETF missing',a.base.isna().sum(),len(a))
a.to_csv(out/'ETF.csv')
for f in parts(a,2022):
 for k in ['base','down','opposite','signal']:
  print(k,f[k].count(),stat(f,k),stat(f,k,'base'))
 w=f.signal.dropna()
 print('vs down',stat(f,'signal','down'),'win',round((w>0).mean(),3),'dd',round((w.cumsum().cummax().clip(lower=0)-w.cumsum()).max(),2),'beta',f.beta[w.index].mean())
print('annual',a.signal.groupby(a.index.year).sum().round(1).to_dict())
e=read('earnings_sp500')
e['ts']=p.to_datetime(e.datetime,utc=True,format='mixed').dt.tz_convert('America/New_York').dt.tz_localize(None)
vx=read('spx_vix_daily')
vx.index=p.to_datetime(vx.date)
band=p.cut(vx.vix.reindex(idx).shift(),[0,15,25,200],right=True,labels=False)
band.loc[vx.vix.reindex(idx).shift()==15]=1
shock=r[names].sub(r.SPY,axis=0).abs()
vol=v[names]/v[names].shift().rolling(20).median()
flag=(shock>=.04)&(vol>=1.5)
print('daily raw',flag.sum().sum(),'with floor',(flag&(c[names]>=10)).sum().sum())
def diagnostic(paths):
 spot=paths[:,0];T=10/365
 def pnl(iv):
  held=n.zeros_like(spot);cash=held.copy();turn=held.copy()
  for j,x in enumerate(paths.T):
   u=iv*n.sqrt(T-j/48/365)
   d1=n.log(x/spot)/u+.5*u
   delta=2*ndtr(d1)-1
   if j in (0,12):
    cash+=(1 if j else -1)*100*(x*delta-spot*(2*ndtr(d1-u)-1))
   target=n.rint(-100*delta) if j<12 else 0
   cash-=(target-held)*x
   turn+=abs(target-held)*x
   held=target
  return cash-5.28-turn*.0001,turn
 lo=n.full(len(spot),.01);hi=lo*300
 good=(pnl(lo)[0]>=0)&(pnl(hi)[0]<=0)
 for _ in range(18):
  mid=(lo+hi)/2
  plus=pnl(mid)[0]>=0
  lo=n.where(plus,mid,lo);hi=n.where(plus,hi,mid)
 return n.where(good,100*mid,n.nan),pnl(mid)[1]*.0001
rows=[]
for sym in names:
 x=bars(sym,list(range(580,941,5)))
 z=n.sort(e.ts[e.symbol==sym].dropna().unique())
 begin=prev.shift()+p.Timedelta(hours=16)
 stop=idx+p.Timedelta(hours=15,minutes=40)
 event=n.searchsorted(z,stop,side='right')>n.searchsorted(z,begin)
 near=flag[sym].shift().eq(True)
 low=((shock[sym]<=.01)&(vol[sym]>=1.5)).shift().eq(True)
 ok=valid(2021)&shock[sym].shift().notna()&vol[sym].shift().notna()
 full=(x>0).all(axis=1)
 print(sym,int((near&ok).sum()),int((near&ok&event).sum()),int((near&ok&~event&~full).sum()))
 w=x[ok&full]
 def rv(y):return 10000*n.sqrt(n.sum(n.diff(n.log(y),axis=1)**2,axis=1))
 y=w.to_numpy()
 f=p.DataFrame(dict(symbol=sym,high=near,low=low,earn=event,hv=r[sym].rolling(20).std().shift(),band=band,volume=vol[sym].shift(),shock=shock[sym].shift()),index=idx).loc[w.index].copy()
 f['rv']=rv(y);f['rv30']=rv(y[:,::6])
 f['iv'],f['cost']=diagnostic(y[:,::6])
 rows.append(f)
a=p.concat(rows).sort_index()
a.to_csv(out/'paths.csv')
print('all inclusive')
for f in parts(a,2021):print(len(f),f.high.sum(),f.rv.mean(),f.rv[f.high].mean(),f.rv[f.high&f.earn].mean())
a=a[~a.earn].copy()
a['base']=a.rv
a['signal']=a.rv.where(a.high)
a['opposite']=a.rv.where(a.low)
a['active']=a.rv.where(a.volume>=1.5)
pairs=[]
for _,g in a.groupby(['symbol',a.index.year,'band']):
 pool=g[~g.high]
 if pool.empty:continue
 for date,row in g[g.high].iterrows():
  match=pool.loc[(pool.hv-row.hv).abs().idxmin()]
  pairs.append([date,row.symbol,match.name,row.hv,match.hv,row.rv,match.rv,row.iv,match.iv])
m=p.DataFrame(pairs,columns='date symbol control hv hv0 rv rv0 iv iv0'.split()).set_index('date')
m.to_csv(out/'matched.csv')
for f,g in zip(parts(a,2021),parts(m,2021)):
 for k in ['base','opposite','active','signal']:
  print(k,f[k].count(),stat(f,k,'base'),round(f[k].mean(),2))
 sub=f[f.high]
 print('days',sub.index.nunique(),'matched',len(g),g.rv0.mean(),stat(g,'rv','rv0'),'30m',f.rv30.mean(),sub.rv30.mean(),'IV median',f.iv.median(),sub.iv.median(),g.iv0.median(),'no root',sub.iv.isna().sum(),'hedge',sub.cost.median())
 print('lift vs active',stat(f,'signal','active'))
 print('symbol count and lift',[(k,len(u[u.high]),round(u.signal.mean()-u.rv.mean(),1)) for k,u in f.groupby('symbol')])
print('annual',a.signal.groupby(a.index.year).count().to_dict())
# Post-screen robustness, no signal changes. Use only past non-signals with
# same symbol, prior VIX bucket and preceding 252 exchange sessions.
# Match closest signal-session RV. Also report within 10% relative distance.

# Reconstruct from all days, including earnings, before matching.
hist=p.read_csv(out/'paths.csv',parse_dates=['date']).pivot(index='date',columns='symbol',values='rv').reindex(idx).shift()
past=[]
for sym,g in a.groupby('symbol'):
 g=g.copy()
 g['prior']=hist[sym].reindex(g.index)
 for dt,row in g[g.high&g.prior.notna()].iterrows():
  pool=g[(~g.high)&(g.index<dt)&(g.index>=idx[idx.get_loc(dt)-252])&(g.band==row.band)&g.prior.notna()]
  if pool.empty:continue
  ctrl=pool.loc[(pool.prior-row.prior).abs().idxmin()]
  past.append([dt,sym,ctrl.name,row.prior,ctrl.prior,row.rv,ctrl.rv])
past=p.DataFrame(past,columns='date symbol control prior prior0 rv rv0'.split()).set_index('date')
past.to_csv(out/'past.csv')
assert (past.index>past.control).all()
for group in [past,past[(past.prior0/past.prior-1).abs()<=.10]]:
 for g in parts(group,2021):
  print('past',len(g),g.prior.mean(),g.prior0.mean(),g.rv.mean(),g.rv0.mean(),stat(g,'rv','rv0'))

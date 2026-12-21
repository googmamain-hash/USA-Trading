"""Local research only. Run with Hermes Python. No network or broker imports."""
from pathlib import Path
import pandas as pd, numpy as np, json
root=Path(r'C:\USA Trading\data')
out=Path(__file__).resolve().parent
def read(name,**kw):
    return pd.read_parquet(root/(name+'.parquet'),**kw)
def hac(a,b=None):
    def influence(x):
        return (x-x.mean()).fillna(0)/x.count()
    s=influence(a)
    mu=a.mean()
    if b is not None:
        s-=influence(b)
        mu-=b.mean()
    var=s.dot(s)+2*sum((1-k/6)*s.dot(s.shift(k,fill_value=0)) for k in range(1,6))
    return mu/np.sqrt(var) if var>0 else np.nan
def report(name,t,split,start,horizon):
    dates=t.index
    end=pd.Series(dates,index=dates).shift(-horizon)
    t=t[(dates.year>=start)&(end<='2026-12-16')&((dates.year<split)==(end.dt.year<split))].copy()
    t.to_csv(out/(name+'.csv'))
    print(name,'n, mean net bp, net t, lift bp, lift t, max drawdown $')
    for label,f in [('H1',t[t.index.year<split]),('H2',t[t.index.year>=split]),('All',t)]:
        for k in f.columns:
            a=f[k]; b=f.base
            wealth=a.fillna(0).cumsum()
            print(label,k,a.count(),*(round(float(x),2) for x in (a.mean(),hac(a),a.mean()-b.mean(),hac(a,b),(wealth.cummax().clip(lower=0)-wealth).max())))
    print('Annual net dollars',t.signal.groupby(t.index.year).sum(min_count=1).round(2).to_dict())
d=read('sp500_daily',columns=['symbol','date','open','close','volume'],filters=[('date','>=','2014-11-01'),('date','<=','2026-12-16')])
spy=read('underlying_daily_long').query("symbol=='SPY'").set_index('date').close.sort_index().loc[:'2026-12-16']
spy.index=pd.to_datetime(spy.index)
d.date=pd.to_datetime(d.date)
def panel(k):return d.pivot(index='date',columns='symbol',values=k).reindex(spy.index)
c,v,o=map(panel,['close','volume','open'])
r=c.pct_change(5,fill_method=None).sub(spy.pct_change(5),axis=0)
ok=(c>=10)&((c*v).shift().rolling(20).median()>=50e6)
ratio=v/v.shift().rolling(20).median()
fwd=(o.shift(-2)/o.shift(-1)-1).where((o.shift(-1)>0)&(o.shift(-2)>0))
days=spy.index.to_series().diff().dt.days.shift(-2)
def basket(mask):
    long=mask&(r<=-.05)
    short=mask&(r>=.05)
    active=long.any(axis=1)&short.any(axis=1)
    incomplete=((long|short)&fwd.isna()).any(axis=1)
    print('Both sides, missing outcomes (includes boundary)',active.sum(),(active&incomplete).sum())
    return (5000*(fwd.where(long).mean(axis=1)-fwd.where(short).mean(axis=1))-2-150*days/365).mask(incomplete)
report('stock',pd.DataFrame(dict(base=basket(ok),signal=basket(ok&(ratio>=2)),opposite=basket(ok&(ratio<1)),equal_weight=10000*fwd.where(ok).mean(axis=1)-2)),2021,2015,2)
def bars(sym):
    a=read('mt5/'+sym+'_d1').set_index('date').sort_index()
    a.index=a.index.tz_localize(None)
    m=read('mt5/'+sym+'_m1',columns=['date']).date.dt.tz_localize(None)
    return a,m.groupby(m.dt.normalize()).agg(['min','max'])
g,gm=bars('GOLD_i')
u,um=bars('US500Cash')
idx=g.index.intersection(u.index).sort_values()
g,u=g.loc[idx],u.loc[idx]
aligned=(gm.reindex(idx)==um.reindex(idx)).all(axis=1).shift(-1,fill_value=False)
ga=g.close-g.close.rolling(100).mean()
ua=u.close-u.close.rolling(100).mean()
lg=(5000*(g.close/g.open-1)-3).shift(-1)
su=(5000*(1-u.close/u.open)-1.5).shift(-1)
base=(lg+su).where(ga.notna()&ua.notna())
sel=(ga>0)&(ua<0)
t=pd.DataFrame(dict(base=base,signal=base.where(sel),opposite=base.where((ga<0)&(ua>0)),gold=lg.where(sel),short_us=su.where(sel)))
report('macro_proxy',t,2019,2012,1)
report('macro_matched',t.where(aligned,axis=0),2019,2012,1)
manifest=json.loads((root/'lse/earn/manifest.json').read_text())
counts=[]
for item in manifest.values():
    if item['status']!='ok':continue
    e=pd.Timestamp(item['date'])
    prev=spy.index[spy.index.get_loc(e)-1]
    a=pd.read_parquet(root.parent/item['file'])
    stamp=a.time.dt.tz_convert('America/New_York').dt.tz_localize(None)
    def pairs(day):
        ids=a.loc[stamp.dt.floor('min')==day+pd.Timedelta('15:40:00'),'symbol']
        return set(ids[ids.str[-9]=='C'].str[-8:])&set(ids[ids.str[-9]=='P'].str[-8:])
    counts.append((e,len(pairs(prev)&pairs(e))))
audit=pd.DataFrame(counts,columns=['event','common_strikes'])
print('Earnings exact 15:40 common C/P strikes, any strike, no quotes',audit.common_strikes.gt(0).groupby(audit.event.dt.year<2024).agg(['sum','size']))

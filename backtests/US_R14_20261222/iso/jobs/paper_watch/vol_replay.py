from core import *
from volatility import state
us=Path('C:/USA Trading/data')
cal=pd.read_csv(ROOT.parent/'ETF_Replication/calendar.csv').date
pre=pd.read_csv(ROOT.parent/'US_Desk/book.csv').date
dates=pd.Index(pd.concat([pre[pre<'2020-01-01'].tail(30),cal]))
a=pd.read_parquet(us/'spx_vix_daily.parquet').merge(pd.read_parquet(us/'vix3m_daily.parquet'),on='date',validate='1:1')
a.index=pd.to_datetime(a.date).dt.strftime('%Y-%m-%d')
a=a[['vix','vix3m']].reindex(dates)
q=pd.read_csv(ROOT.parent/'dolt_work/ohlcv.csv').query("act_symbol=='SPY'").set_index('date').close
a['rv20']=np.log(q.reindex(dates)).diff().rolling(20).std()*np.sqrt(252)*100
b=pd.read_csv(ROOT.parent/'US_Watch/replay.csv').query("status=='done'").set_index('date')
assert (b.prev==pd.Series(dates,index=dates).shift().loc[b.index]).all()
b=b[['prev','net']].join(a.shift())
b['net']*=1e4
b['state']=[state(*r) if np.isfinite(r).all() else 'unknown' for r in b[['vix','vix3m','rv20']].values]
b.to_csv(ROOT/'vol_ledger.csv')
rows=[]
def estimate(x):
 v=x.abs()
 return v.mean(),(v-v.mean()).reindex(grid,fill_value=0).to_numpy()/max(len(v),1)
def hac(m,u):
 s=np.sqrt(u@u+2*sum((1-i/6)*(u[i:]@u[:-i]) for i in range(1,6)))
 return m/s if s>1e-9 else np.nan
for label,yy in [('H1',[2020,2021,2022]),('H2',[2023,2025]),('test',[2020,2021,2022,2023,2025]),('dev',[2024])]:
 grid=cal[cal.str[:4].astype(int).isin(yy)]
 g=b[b.index.isin(grid)]
 h=g[g.state!='unknown']
 m,u=estimate(h.net)
 for arm,z in [('baseline',h),*list(h.groupby('state'))]:
  v=z.net
  p,x=estimate(v)
  c=(1+v/10000).cumprod()
  rows.append(dict(split=label,regime=arm,n=len(v),absBP=p,lift=p-m,liftT=hac(p-m,x-u),netBP=v.mean(),win=(v>0).mean(),pf=v[v>0].sum()/-v[v<0].sum() if (v<0).any() else None,ddPct=100*(c/c.cummax().clip(lower=1)-1).min(),tailBP=v.nsmallest(int(np.ceil(len(v)*.05))).mean(),excluded=len(g)-len(h)))
r=pd.DataFrame(rows);r.to_csv(ROOT/'vol_stats.csv',index=False)
print(r.round(2).to_string(index=False))

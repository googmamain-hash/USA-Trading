from pathlib import Path
import pandas as p, numpy as np, json
root=Path(r'C:\USA Trading')
src=root/'backtests/local_ai_phase2_20261220'
out=Path(__file__).parent
def load(name):return p.read_csv(src/(name+'.csv'),parse_dates=['date'])
a=load('paths').merge(load('my_panel')[['date','symbol','earn_lit_sp500','earn_study_sp500']],on=['date','symbol'],validate='1:1')
assert len(a)==24015 and (a.earn==a.earn_study_sp500).all()
calendar=p.DatetimeIndex(p.to_datetime(p.read_parquet(root/'data/underlying_daily_long.parquet').date.unique())).sort_values()
def first_expiry(sym,date):
 ex=exp[sym]
 valid=ex[(ex>=date+p.Timedelta(days=7))&(ex<=date+p.Timedelta(days=14))]
 return valid.min()
exp={s:p.to_datetime(json.loads((root/f'data/lse/expiries_{s}.json').read_text())) for s in a.symbol.unique()}
def compare(col):
 data=[]
 for s,t in a.groupby('symbol'):
  t=t.set_index('date').sort_index()
  t['prior']=t.rv.reindex(calendar).shift().reindex(t.index)
  t=t[~t[col]]
  for dt,row in t[t.high&t.prior.notna()].iterrows():
   choices=t[(~t.high)&(t.index<dt)&(t.index>=calendar[calendar.get_loc(dt)-252])&(t.band==row.band)&t.prior.notna()]
   if choices.empty:continue
   ctrl=choices.loc[(choices.prior-row.prior).abs().idxmin()]
   if abs(ctrl.prior/row.prior-1)>.10:continue
   data.append([s,dt,ctrl.name,row.rv30,ctrl.rv30,first_expiry(s,dt),first_expiry(s,ctrl.name)])
 z=p.DataFrame(data,columns='symbol date control rv30 ctrl30 expiry ctrl_expiry'.split()).sort_values(['date','symbol'])
 z['half']=np.where(z.date.dt.year<2021,'H1','H2')
 z['lift']=z.rv30-z.ctrl30
 z['variance_lift']=z.rv30**2-z.ctrl30**2
 if col=='earn':
  old=load('past')
  old=old[(old.prior0/old.prior-1).abs()<=.1]
  old.control=p.to_datetime(old.control)
  assert len(z)==len(old)==len(z.merge(old,on=['symbol','date','control']))==537
  z.to_csv(out/'pairs.csv',index=False)
  ready=z.dropna(subset=['expiry','ctrl_expiry'])
  pilot=ready.groupby(['symbol','half']).head(1)
  print('expiry available',len(ready),'pilot',len(pilot))
  pilot[['symbol','date','expiry','control','ctrl_expiry','half']].to_csv(out/'pilot.csv',index=False)
  print('control uniqueness',len(z.drop_duplicates(['symbol','control'])))
  print('pooled by ticker',z.groupby('symbol').lift.agg(['size','mean']).round(1))
 for half in ['H1','H2','all']:
  b=a[~a[col]]
  w=z
  if half!='all':
   b=b[(b.date.dt.year<2021)==(half=='H1')]
   w=z[z.half==half]
  def stat(k):
   mu=w[k].mean()
   x=(w[k]-mu).groupby(w.date).sum().reindex(calendar,fill_value=0)/len(w)
   se=np.sqrt(x.dot(x)+2*sum((1-i/6)*x.dot(x.shift(i,fill_value=0)) for i in range(1,6)))
   return (round(float(mu),2),round(float(mu/se),2))
  print(col,half,'all/low/high',*[ (len(k),round(float(k.rv30.mean()),2)) for k in [b,b[b.low],b[b.high]]])
  print('paired',len(w),round(w.rv30.mean(),2),round(w.ctrl30.mean(),2),'beat',round((w.lift>0).mean(),3),'lift/t',stat('lift'),'variance/t',stat('variance_lift'),'top5 / net',round(w.variance_lift.nlargest(5).sum()/w.variance_lift.sum(),3))
compare('earn')
compare('earn_lit_sp500')

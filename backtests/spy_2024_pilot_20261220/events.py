from pathlib import Path
import os,sys,pandas as pd,numpy as np
os.chdir(Path(__file__).resolve().parent)
root=Path('C:/USA Trading/data')
if '--build' in sys.argv:
 s=pd.read_parquet(root/'underlying_daily_long.parquet').query("symbol=='SPY'").copy()
 s.date=pd.to_datetime(s.date);s=s.set_index('date').sort_index().loc[:'2026-12-16']
 cal=s.index.to_series()
 (s.close/s.open-1).rename('spy').to_csv('spy.csv')
 e=pd.read_parquet(root/'earnings_sp500.parquet').dropna(subset=['eps_rep','eps_est']).drop_duplicates().copy()
 t=pd.to_datetime(e.datetime,utc=True,format='mixed').dt.tz_convert('America/New_York').dt.tz_localize(None)
 m=t.dt.hour*60+t.dt.minute
 e['D']=t.dt.normalize().where(m<570,t.dt.normalize().map(cal.shift(-1)))
 e=e[((m<570)|(m>=960))&t.dt.normalize().isin(cal.index)].dropna(subset=['D'])
 e['date']=e.D.map(cal.shift(-1))
 e=e[(e.D.dt.year>=2015)&e.date.notna()&((e.D.dt.year<2021)==(e.date.dt.year<2021))].copy()
 dup=e.duplicated(['symbol','D'],keep=False)
 print('ambiguous rows excluded',dup.sum())
 e=e[~dup].copy()
 a=pd.read_parquet(root/'sp500_daily.parquet',columns=['symbol','date','open','close'])
 a.date=pd.to_datetime(a.date)
 a=a[a.date.isin(cal.index)].pivot(index='date',columns='symbol',values=['open','close']).reindex(cal.index)
 ix=pd.MultiIndex.from_frame(e[['D','symbol']])
 for k,v in [('prev',a.close.shift()),('reaction_close',a.close),('entry',a.open.shift(-1)),('exit',a.close.shift(-1))]:
  e[k]=v.stack().reindex(ix).to_numpy()
 e=e[(e.prev>0)&(e.reaction_close>=10)&(e.eps_rep!=e.eps_est)&(e.prev!=e.reaction_close)&((e.reaction_close/e.prev-1).abs()<=.35)]
 e.sort_values(['date','symbol']).to_csv('events.csv',index=False)
spy=pd.read_csv('spy.csv',parse_dates=['date']).set_index('date').spy
book=pd.read_csv('book.csv',parse_dates=['date']).set_index('date').combined_ret
e=pd.read_csv('events.csv',parse_dates=['date','D'])
assert not e.duplicated(['date','symbol']).any()
up=e.reaction_close>e.prev;beat=e.eps_rep>e.eps_est
e['r']=e.exit/e.entry-1
bad=e.loc[~((e.entry>0)&(e.exit>0)),'date'].unique()
print('unscored dates missing prices',len(bad))
daily=pd.DataFrame(index=pd.DatetimeIndex(sorted(e.date.unique()),name='date'))
fee=2+.5*300/360
for label,buy,sell in [('signal',beat&~up,~beat&up),('reversal',~up,up),('eps',beat,~beat),('aligned',~beat&~up,beat&up)]:
 x=e[buy].groupby('date').r;y=e[sell].groupby('date').r
 daily[label]=5000*(x.mean()-y.mean())-fee
 if label=='signal':
  daily['nlong']=x.size();daily['nshort']=y.size()
  daily['long_bp']=x.mean()*10000-2;daily['short_bp']=-y.mean()*10000-2-300/360
daily=daily.drop(index=bad)
daily['spy']=spy;daily['book']=book
daily.to_csv('daily.csv')
def t(x):
 x=x.dropna()
 u=(x-x.mean()).reindex(spy.index,fill_value=0)/max(len(x),1)
 v=u.dot(u)+2*sum((1-j/6)*u.dot(u.shift(j,fill_value=0)) for j in range(1,6))
 return x.mean()/np.sqrt(v) if v>0 else np.nan
results=[];risk=[]
for h,z in [('H1',daily.loc[:'2020']),('H2',daily.loc['2021':]),('all',daily)]:
 f=z.dropna(subset=['signal']);x=f.signal
 for k in ['reversal','eps','aligned']:
  a=f.dropna(subset=[k])
  diff=a.signal-a[k]
  results.append([h,k,z[k].count(),z[k].mean(),len(a),a.signal.mean(),a[k].mean(),diff.mean(),t(diff)])
 eq=np.r_[1,(1+x/1e4).cumprod()]
 risk.append([h,len(f),x.mean(),t(x),f.long_bp.mean(),f.short_bp.mean(),(x>0).mean(),x.cov(f.spy)/1e4/f.spy.var(),x.corr(f.book),f.book.count(),100*(eq/np.maximum.accumulate(eq)-1).min(),x.nsmallest(int(np.ceil(len(x)*.05))).mean(),x.min(),x.max(),((f.nlong==1)|(f.nshort==1)).sum()])
for name,rows,cols in [('baseline',results,'half arm all_n all_bp matched signal_bp control_bp lift_bp lift_t'),('risk',risk,'half n net_bp t long_bp short_bp win beta book_corr book_n dd_pct es5_bp worst best thin')]:
 out=pd.DataFrame(rows,columns=cols.split());print(out.round(3).to_string(index=False));out.to_csv(name+'.csv',index=False)
daily.groupby(daily.index.year).signal.agg(['count','mean','sum']).to_csv('annual.csv')

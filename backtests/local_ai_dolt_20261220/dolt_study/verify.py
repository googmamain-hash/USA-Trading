from pathlib import Path
import pandas as p,numpy as np
o=Path(__file__).resolve().parent
for name in ['convexity','callspread','skew']:
 a=p.read_csv(o/(name+'.csv'),parse_dates=['date','entry','exit','expiry'])
 assert (a.date<a.entry).all() and (a.entry<a.exit).all() and (a.exit<a.expiry).all()
 assert not a.duplicated(['date','act_symbol']).any()
 g=a[a.signal].dropna(subset=['net']).copy()
 assert (g.mid>=g.net-.000001).all()
 if name=='callspread':assert (g.strike1>g.strike2).all()
 print(name)
 print('years',g.groupby(g.date.dt.year).net.agg(['count','mean']).round(2))
 for half in ['H1','H2','pooled']:
  w=g if half=='pooled' else g[g.half==half]
  if len(w):
   v=w.groupby('exit').net.sum().cumsum()
   print(half,'dates',w.date.nunique(),'win',round((w.net>0).mean(),3),'worst package',round(w.net.min(),2),'realized DD',round((v.cummax().clip(lower=0)-v).max(),2),'median',round(w.net.median(),2),'single largest ticker share',round(w.act_symbol.value_counts(normalize=True).max(),3))
 print('spread paid',round((g.mid-g.net).mean(),2))

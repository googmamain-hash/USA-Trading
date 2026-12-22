"""Prospective analysis, strictly paired decisions. No promotion logic or broker access."""
from books import *
def analyze(root):
 counts=report(root)
 if counts.get('error'):return counts['error']
 if not counts['n']:return 'No completed matched forward nights.'
 a=pd.read_csv(root/'paired_bp.csv')
 rows=[]
 for label,f in [('H1',a[a.date<'2028']),('H2',a[a.date>='2028']),('pooled',a)]:
  if f.empty:continue
  f=rescore(f)
  grid=[str(d.date()) for d in pd.date_range(f.date.min(),f.date.max()) if close(d.date())]
  def hac(v):
   x=pd.Series((v-v.mean()).to_numpy(),index=f.date).reindex(grid,fill_value=0.).to_numpy()
   se=np.sqrt(x@x+2*sum((1-j/6)*(x[j:]@x[:-j]) for j in range(1,6)))
   return v.sum()/se if se>1e-9 else np.nan
  for k in ['A','B','C','B_constant','C_constant']:
   v=f[k]
   c=(1+v/10000).cumprod()
   ctrl=f[k+'_constant'] if k in ['B','C'] else f.A
   rows.append(dict(period=label,arm=k,n=len(f),flagged=int(f.flag.sum()),mean_bp=v.mean(),t=hac(v),lift_A=(v-f.A).mean(),t_A=hac(v-f.A),lift_control=(v-ctrl).mean(),t_control=hac(v-ctrl),dd_pct=100*(c/c.cummax().clip(lower=1)-1).min(),tail_bp=v.nsmallest(int(np.ceil(len(v)*.05))).mean(),win=(v>0).mean(),PF=v[v>0].sum()/-v[v<0].sum() if (v<0).any() else np.nan))
 out=pd.DataFrame(rows);out.to_csv(root/'forward_stats.csv',index=False)
 return out.round(3).to_string(index=False)
if __name__=='__main__':print(analyze(Path(__file__).resolve().parent))

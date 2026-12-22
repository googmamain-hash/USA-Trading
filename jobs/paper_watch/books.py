"""Paper records only. Calendar source https://www.nyse.com/trade/hours-calendars"""
from datetime import date,timedelta,datetime
from pathlib import Path
import json,os,tempfile
import pandas as pd,numpy as np
from zoneinfo import ZoneInfo
ET=ZoneInfo('America/New_York')
holidays={str(y)+'-'+m for y,mm in {
2026:'01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25',
2027:'01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24',
2028:'01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25'}.items() for m in mm.split()}
early=set('2026-11-27 2026-12-24 2027-11-26 2028-07-03 2028-11-24'.split())
def close(d):
 if not 2026<=d.year<=2028:raise ValueError('refresh calendar')
 return 0 if d.weekday()>=5 or str(d) in holidays else 780 if str(d) in early else 960
def following(d):
 while True:
  d+=timedelta(days=1)
  if close(d):return d
def lock(p,obj):
 with tempfile.NamedTemporaryFile(mode='w',dir=p.parent,delete=False,encoding='utf8') as tmp:
  json.dump(obj,tmp,allow_nan=False)
 try:
  if os.name=="nt":os.rename(tmp.name,p)
  else:os.link(tmp.name,p)
 except FileExistsError:pass
 finally:Path(tmp.name).unlink(missing_ok=True)
 return json.loads(p.read_text())
def decision(root,start,finish,r):
 d=start.date()
 if not (close(d)==960 and finish.date()==d and start<=finish and start.hour==finish.hour==15 and start.minute>=55 and finish.minute<=56 and r.get('asof')=='15:54'):return None
 return lock(root/f'decision_{d}.json',dict(r,requested=start.isoformat(),locked=finish.isoformat(),exit=str(following(d))))
def settle(root,bars,now):
 for p in sorted(root.glob('decision_*.json')):
  d=date.fromisoformat(p.stem[9:])
  obj=json.loads(p.read_text())
  x=following(d)
  file=root/f'outcome_{d}.json'
  if file.exists() or not obj['candidates'] or now<datetime(x.year,x.month,x.day,9,31,tzinfo=ET):continue
  names=obj['candidates'].split(',')
  try:
   a=bars['Open'].loc[datetime(d.year,d.month,d.day,15,57,tzinfo=ET),names]
   b=bars['Open'].loc[datetime(x.year,x.month,x.day,9,30,tzinfo=ET),names]
  except KeyError:continue
  if a.ndim!=1 or b.ndim!=1 or not np.isfinite([a,b]).all() or min(a.min(),b.min())<=0:continue
  r=b/a-1-.0002
  lock(file,dict(date=str(d),exit=str(x),entry=a.to_dict(),finish=b.to_dict(),contribution=(r/len(names)).to_dict(),base=float(r.mean()),flag=obj['flag']))
def report(root):
 unknown=pending=0;results=[];block=0;last=None
 for p in sorted(root.glob('decision_*.json')):
  d=date.fromisoformat(p.stem[9:])
  obj=json.loads(p.read_text())
  if last and following(last)!=d:block+=1
  last=d
  if not obj['candidates']:continue
  if obj['flag'] is None:unknown+=1;block+=1;continue
  file=root/f'outcome_{d}.json'
  if not file.exists():pending+=1;block+=1;continue
  v=json.loads(file.read_text())
  results.append(dict(date=str(d),block=block,A=v['base']*1e4,flag=v['flag']))
 summary=dict(n=len(results),unknown=unknown,pending=pending,flagged=sum(int(i['flag']) for i in results),A=None,B=None,C=None)
 if not results:return summary
 f=pd.DataFrame(results)
 f=rescore(f)
 for k in ['A','B','C','B_constant','C_constant']:summary[k]=round(float(f[k].sum()),3)
 with tempfile.NamedTemporaryFile(mode='w',dir=root,delete=False,encoding='utf8',newline='') as tmp:
  temp=Path(tmp.name)
 try:
  f.to_csv(temp,index=False)
  os.replace(temp,root/'paired_bp.csv')
 except PermissionError:
  summary['error']='paired_bp.csv is locked. Close it to refresh the file.'
 finally:
  temp.unlink(missing_ok=True)
 return summary


def rescore(f):
 """Re-estimate descriptive participation and edge costs within this window."""
 f=f.copy()
 def score(w):
  before=w.groupby(f.block).shift().fillna(0)
  terminal=w.where(~f.block.duplicated(keep='last'),0)
  return w*f.A-(w-before).abs()-terminal
 for k,factor in [('B',1.),('C',.5)]:
  w=1-factor*f.flag.astype(float)
  f[k]=score(w)
  f[k+'_constant']=score(pd.Series(w.mean(),index=w.index))
 return f

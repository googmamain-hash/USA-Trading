from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent
NAMES='SPY QQQ AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO'.split()
def assess(ret,chain,spot):
 if set(ret)!=set(NAMES) or not np.isfinite(list(ret.values())).all() or not np.isfinite(spot) or spot<=0:raise ValueError('missing prices')
 neg=[s for s in NAMES if ret[s]<0]
 stress=len(neg)>=8 and ret['SPY']<0 and ret['QQQ']<0
 result=dict(candidates=','.join(neg),count=len(neg),stress=stress,flag=None,ratio=None)
 if chain is None:return result
 totals={}
 for kind,sign in [('put',-1),('call',1)]:
  dist=sign*(chain.strike/spot-1)
  g=chain[(chain.type==kind)&(dist>0)&(dist<=.02+1e-12)]
  if len(g)<3 or g.strike.duplicated().any() or not np.isfinite(g.open_interest).all() or (g.open_interest<0).any():return result
  totals[kind]=int(g.open_interest.sum())
  if totals[kind]<=0:return result
 p,c=totals['put'],totals['call']
 result.update(puts=p,calls=c,ratio=p/c,flag=bool(stress and 2*p>=3*c))
 return result

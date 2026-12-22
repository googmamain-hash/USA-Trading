"""Estimate next absolute SPY overnight gap from past gaps. Research only."""
from pathlib import Path
import numpy as np
import pandas as pd
from desk import PROJECT

def evaluate(frame):
    a=frame.loc[frame.symbol=='SPY'].sort_values('date').reset_index(drop=True)
    if a.date.duplicated().any() or not (a.next_date>a.date).all() or not np.isfinite(a.gap).all():
        raise ValueError('invalid history')
    if not (a.next_date.iloc[:-1].values==a.date.iloc[1:].values).all():
        raise ValueError('discontinuous history')
    y=a.gap.abs()*10000
    X=np.array([y.shift(1).rolling(n).mean() for n in (1,5,20,60)]).T
    rows=[]
    for i in range(564,len(a)):
        x=X[i-504:i]
        target=y.iloc[i-504:i].to_numpy()
        scale=x.std(axis=0).clip(min=1e-8)
        z=(x-x.mean(axis=0))/scale
        coef=np.linalg.solve(z.T@z+10*np.eye(4),z.T@(target-target.mean()))
        pred=max(0,float(target.mean()+((X[i]-x.mean(axis=0))/scale)@coef))
        rows.append((a.date.iloc[i],pred,target.mean(),y.iloc[i]))
    return pd.DataFrame(rows,columns=['date','ridge_bp','prior_mean_bp','actual_bp'])

def scores(d):
    if len(d)<2:raise ValueError('insufficient observations')
    for name,s in [('first',d.iloc[:len(d)//2]),('second',d.iloc[len(d)//2:]),('all',d)]:
        print(name,s.date.iloc[0],s.date.iloc[-1],len(s),'RMSE bp ridge / prior mean',
              *[round(np.sqrt(((s[c]-s.actual_bp)**2).mean()),3) for c in ['ridge_bp','prior_mean_bp']])

if __name__=='__main__':
    result=evaluate(pd.read_parquet(PROJECT/'data/last30_12names.parquet'))
    scores(result)

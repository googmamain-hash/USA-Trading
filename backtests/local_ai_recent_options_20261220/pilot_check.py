"""Offline QA. Adjacent raw files only. Never sends requests or orders."""
import pandas as pd
from pathlib import Path
here=Path(__file__).parent
def check(stem,day,exp):
    folder=here/'raw'/stem
    if not all((folder/name).exists() for name in ['spot.parquet','contracts.csv','bars.parquet']):
        return 'INPUT_MISSING',None,0,0
    def read(file):
        t=pd.read_parquet(folder/file)
        dt=t.time.dt.tz_convert('America/New_York')
        assert (dt.dt.second==0).all() and (dt.dt.microsecond==0).all()
        t=t.assign(minute=dt.dt.hour*60+dt.dt.minute)
        return t[dt.dt.strftime('%Y-%m-%d')==day]
    spot=read('spot.parquet')
    assert not spot.minute.duplicated().any()
    prices=spot.set_index('minute').open
    grid=set(range(580,941,30))
    if not grid.issubset(prices.index) or not (prices.loc[sorted(grid)]>0).all():
        return 'SPOT_INCOMPLETE',None,0,0
    c=pd.read_csv(folder/'contracts.csv')
    c=c[(c.expiry==exp)&(c.multiplier==100)&(c.standard==1)&(c.listed_at_entry==1)]
    if c.empty:return 'NO_LISTINGS',None,0,0
    strike=min(c.strike.unique(),key=lambda k:(abs(k-prices[580]),k))
    legs=c[c.strike==strike]
    if len(legs)!=2 or set(legs.side)!={'C','P'}:return 'BAD_PAIR',strike,0,0
    assert legs.symbol.nunique()==2
    bars=read('bars.parquet')
    bars=bars[bars.symbol.isin(legs.symbol)&(bars.open>0)&(bars.volume>0)]
    assert not bars.duplicated(['symbol','minute']).any()
    seen=set(bars.groupby('minute').size().loc[lambda x:x==2].index)&grid
    return ('COMPLETE_CANDLES' if seen==grid else 'PARTIAL'),strike,len(seen),int({580,940}<=seen)
if __name__=='__main__':
    rows=[]
    for row in pd.read_csv(here/'pilot.csv').itertuples():
        for role,day,exp in [('event',row.date,row.expiry),('control',row.control,row.ctrl_expiry)]:
            stem=f'{row.symbol}_{day}_{exp}'
            rows.append([stem,role,row.half,*check(stem,day,exp)])
    df=pd.DataFrame(rows,columns='stem role half status strike checkpoints endpoints'.split())
    print(df.status.value_counts())
    df.to_csv(here/'pilot_status.csv',index=False)

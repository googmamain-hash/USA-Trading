from pathlib import Path
import pandas as pd
out=Path(__file__).parent
base=Path('C:/USA Trading/data/lse/earn')
pairs=pd.read_csv(out/'pairs.csv')
grid=pd.Index(range(580,941,30))
frames=[]
for file in base.glob('*.parquet'):
    ticker,_,expiry=file.stem.split('_')
    target=pairs[pairs.symbol==ticker]
    wanted=set(target.loc[target.expiry==expiry,'date'])|set(target.loc[target.ctrl_expiry==expiry,'control'])
    if not wanted:continue
    bars=pd.read_parquet(file,columns=['time','symbol'])
    ts=bars.time.dt.tz_convert('America/New_York')
    bars['date']=ts.dt.strftime('%Y-%m-%d')
    bars['minute']=ts.dt.hour*60+ts.dt.minute
    bars['ticker']=ticker
    bars['expiry']=expiry
    frames.append(bars[bars.date.isin(wanted)])
rows=[]
for (ticker,expiry,date),g in pd.concat(frames).groupby(['ticker','expiry','date']):
    z=g[g.minute.isin(grid)].copy()
    z['strike']=z.symbol.str[-8:]
    z['side']=z.symbol.str[-9]
    count=z.groupby(['strike','minute']).side.nunique()
    hits=count[count==2].reset_index()
    n=hits.groupby('strike').size()
    rows.append([ticker,date,expiry,len(g),int(n.max()) if len(n) else 0,len(set(hits.loc[hits.minute==580,'strike'])&set(hits.loc[hits.minute==940,'strike']))])
audit=pd.DataFrame(rows,columns=['ticker','date','expiry','bars','max_dual_checkpoints','strikes_both_ends'])
print(audit.to_string(index=False))
audit.to_csv(out/'coverage.csv',index=False)

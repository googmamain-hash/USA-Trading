from pathlib import Path
import pandas as pd
import os
os.chdir(Path(__file__).resolve().parent)
a=pd.read_csv('../US_Calendar/pairs.csv')
a=a[(a.act_symbol=='SPY')&a.entry_ok&a.date.str.startswith('2024')&a.exit.str.startswith('2024')]
a=a[a.groupby('date').date.transform('size')==2]
a[['date','exit','front','back','strike','call_put']].to_csv('original.csv',index=False)
print(len(a)//2)
s=pd.read_csv('../dolt_work/ohlcv.csv').query("act_symbol=='SPY'").set_index('date').close
cal=pd.read_csv('spy.csv').date
x=pd.DataFrame(dict(date=cal,exit=cal.shift(-5),spot=cal.shift(1).map(s)))
x[x.date.str.startswith('2024')&x.exit.str.startswith('2024')].to_csv('dates.csv',index=False)

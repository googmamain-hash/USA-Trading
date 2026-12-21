from pathlib import Path
import pandas as p,subprocess as sp,os
os.environ['DOLT_DISABLE_METRICS']='true'
home=Path(__file__).resolve().parent
repo=Path('C:/USA Trading')
exe=repo/'.tools/dolt/dolt-windows-amd64/bin/dolt.exe'
names=sorted(set(p.read_parquet(repo/'data/sp100_daily.parquet').symbol)-set('AAPL AMD AMZN AVGO GOOGL GOOG META MSFT MU NVDA TSLA'.split()))[::3]
print(names,flush=True)
for table,cols in [('split','act_symbol,ex_date,to_factor'),('ohlcv','date,act_symbol,close'),('option_chain','date,act_symbol,expiration,strike,call_put,bid,ask')]:
 opt=table=='option_chain'
 where='act_symbol in ('+','.join(map(repr,names+([] if opt else ['SPY'])))+')'
 with (home/('daily.csv' if opt else table+'.csv')).open('wb') as f:
  header=(cols+'\n').encode()
  f.write(header)
  for yr in ([2020] if table=='split' else range(2020 if opt else 2019,2027)):
   sql=f'select {cols} from {table} where {where};'
   if table!='split':
    clause=' and datediff(expiration,date) between 14 and 28' if opt else ''
    sql=''.join(f"select {cols} from {table} where date='{d:%Y-%m-%d}' and {where}{clause};\n" for d in p.bdate_range(f'{yr}-01-01',min(f'{yr}-12-31','2026-12-18')))
   data=sp.run([exe,'sql','-r','csv'],cwd=home/('options' if opt else 'stocks'),input=sql.encode(),stdout=sp.PIPE,check=True).stdout.replace(b'\r\n',b'\n').replace(header,b'')
   f.write(data)
   print(table,yr,len(data),flush=True)

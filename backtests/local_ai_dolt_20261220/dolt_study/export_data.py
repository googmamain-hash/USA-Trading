"""Run on writable Dolt snapshots only. Exports unchanged inputs beside dolt_study."""
import subprocess as sp, pathlib as pl, pandas as pd, os
os.environ['DOLT_DISABLE_METRICS']='true'
root=pl.Path(__file__).resolve().parent.parent/'dolt_work'
exe=r'C:\USA Trading\.tools\dolt\dolt-windows-amd64\bin\dolt.exe'
tick='SPY QQQ IWM DIA XLF XLE XLY XLV XLU XLI XLP XLK XLB XLC XLRE AAPL AMD AMZN AVGO GOOGL META MSFT MU NVDA TSLA GLD TLT EEM HYG SLV'.split()
where='act_symbol in ('+','.join(map(repr,tick))+')'
for table,cols in [('split','*'),('dividend','*'),('ohlcv','date,act_symbol,close')]:
 with (root/(table+'.csv')).open('xb') as f:
  sp.run([exe,'sql','-r','csv','-q',f"select {cols} from {table} where {where}"],cwd=root/'stocks',stdout=f,check=True)
cols='date,act_symbol,expiration,strike,call_put,bid,ask,vol,delta'
dates=pd.bdate_range('2020-01-01','2026-12-18')
with (root/'daily.csv').open('xb') as f:
 f.write((cols+'\n').encode())
 for year in range(2020,2027):
  sql=''.join(f"select {cols} from option_chain where date='{d:%Y-%m-%d}' and {where} and datediff(expiration,date) between 10 and 45;\n" for d in dates[dates.year==year])
  res=sp.run([exe,'sql','-r','csv'],cwd=root/'options',input=sql.encode(),stdout=sp.PIPE,check=True)
  f.write(res.stdout.replace(b'\r\n',b'\n').replace((cols+'\n').encode(),b''))

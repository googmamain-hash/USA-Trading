import subprocess as sp, pathlib as pl
root=pl.Path(__file__).resolve().parent.parent/'dolt_work'
exe=r'C:\USA Trading\.tools\dolt\dolt-windows-amd64\bin\dolt.exe'
tick='SPY QQQ IWM DIA XLF XLE XLY XLV XLU XLI XLP XLK XLB XLC XLRE AAPL AMD AMZN AVGO GOOGL META MSFT MU NVDA TSLA GLD TLT EEM HYG SLV'.split()
where='act_symbol in ('+','.join(map(repr,tick))+')'
for db,table,cols in [('stocks','split','*'),('stocks','dividend','*'),('stocks','ohlcv','date,act_symbol,close'),('options','option_chain','date,act_symbol,expiration,strike,call_put,bid,ask,vol,delta')]:
 with (root/(table+'.csv')).open('wb') as out:
  sp.run([exe,'sql','-r','csv','-q',f"select {cols} from {table} where {where}"],cwd=root/db,stdout=out,check=True)
 print(table,flush=True)

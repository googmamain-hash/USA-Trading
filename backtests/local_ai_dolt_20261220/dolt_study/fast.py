from pathlib import Path
import subprocess as sp,pandas as pd
exec(Path(__file__).with_name('extract.py').read_text().split('for db,table')[0])
cols='date,act_symbol,expiration,strike,call_put,bid,ask,vol,delta'
dates=pd.bdate_range('2020-01-01','2026-12-18')
with (root/'daily.csv').open('wb') as f:
 f.write((cols+'\n').encode())
 for year in range(2020,2027):
  sql=''.join(f"select {cols} from option_chain where date='{d:%Y-%m-%d}' and {where} and datediff(expiration,date) between 10 and 45;\n" for d in dates[dates.year==year])
  res=sp.run([exe,'sql','-r','csv'],cwd=root/'fast',input=sql.encode(),stdout=sp.PIPE,check=True)
  data=res.stdout.replace((cols+'\n').encode(),b'')
  f.write(data);f.flush()
  print(year,len(data),data[:90],flush=True)

from core import *
from stock_context import context,_dates
from universe import STOCKS
from scanner import _load
import json
from source import now
t=now();dates=_dates(t.date())
c=context(t);q=pd.read_csv(ROOT.parent/'dolt_work/ohlcv.csv')
out=[]
for s in STOCKS:
 p=json.loads((ROOT/f'{s}_latest.json').read_text())
 raw,stamp,exp=_load(ROOT/'options'/str(t.date())/p['filename'])
 assert raw['symbol']==s and len(raw['rows'])==p['rows']
 d=q[q.act_symbol==s].set_index('date').close.reindex(dates)
 assert d.notna().all()
 rv=100*np.sqrt(252)*np.log(d).diff().std()
 assert abs(rv-c[s]['rv20'])<.001
 r=pd.DataFrame(raw['rows'].values())
 assert ((r.bid>0)&(r.ask>=r.bid)).sum()==p['valid_quotes']
 oi=r.groupby('side').openInterest.sum(min_count=1)
 out.append(dict(symbol=s,expiry=exp,received=stamp,spot=p['spot'],rows=len(r),valid=p['valid_quotes'],calls=oi.get('call'),puts=oi.get('put'),rv20=c[s]['rv20'],rv_check=rv,excess_bp=c[s]['excess_bp'],estimated_event=c[s]['earnings'],status=c[s]['earnings_status']))
a=pd.DataFrame(out)
a.to_csv(ROOT/'first_audit.csv',index=False)
print(a.drop(columns=['received','rv_check']).round(2).to_string(index=False))
print('TOTAL',a.rows.sum(),a.valid.sum())

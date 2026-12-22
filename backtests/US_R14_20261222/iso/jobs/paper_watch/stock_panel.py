"""Paper-only, independent of the LAST30 basket."""
import math
from universe import STOCKS
from collector import market
from health import audit
from stock_context import context
from core import ROOT
def usable(x):
 return isinstance(x,(int,float)) and math.isfinite(x)
def enrich(data,ctx,health):
 eligible=[]
 for s,o in data.items():
  o.update(ctx.get(s,{}))
  o.update(health=health.get(s,{}),rank=None,liquid_share=None,atm_iv=None,iv_gap=None)
  if o.get('status')!='OK' or o.get('symbol')!=s:continue
  a=o.get('atm_call') or {};b=o.get('atm_put') or {}
  if not usable(a.get('strike')) or a['strike']!=b.get('strike'):continue
  if not all(usable(l.get('spread')) and 0<=l['spread']<=.20 and usable(l.get('volume')) and l['volume']>0 and usable(l.get('iv')) and 0.0001<l['iv']<10 and 0<(l.get('bid') or 0)<=(l.get('ask') or 0) for l in [a,b]):continue
  o['atm_iv']=50*(a['iv']+b['iv'])
  if usable(o.get('rv20')):o['iv_gap']=o['atm_iv']-o['rv20']
  if o.get('rows',0)>=o.get('valid_quotes',0)>=10 and usable(o.get('median_spread')):
   o['liquid_share']=o['liquid']/o['rows']
   eligible.append((-o['liquid_share'],o['median_spread'],s))
 for i,(_,__,s) in enumerate(sorted(eligible),1):data[s]['rank']=i
 return data
def panel(t):
 return enrich(market(t,STOCKS),context(t),audit(ROOT,t,STOCKS)['symbols'])

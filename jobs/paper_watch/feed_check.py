"""Local troubleshooting and monitoring. No credentials or brokerage connections."""
import socket
from datetime import datetime
from books import ET,close
from html import escape
from universe import STOCKS,ETFS

def connectivity():
    results={}
    for name in ('query1.finance.yahoo.com','query2.finance.yahoo.com'):
        try:results[name]='RESOLVED' if socket.getaddrinfo(name,443) else 'EMPTY'
        except OSError as e:results[name]='DNS ERROR '+str(e.errno)
    return results

def status(t,quotes,vol):
    t=t.astimezone(ET)
    if not 571<=t.hour*60+t.minute<close(t.date()):return dict(state='OUTSIDE COLLECTION')
    usable=0
    dns=0
    for sym in STOCKS+ETFS:
        row=quotes.get(sym,{})
        if row.get('reason')=='DNSError':dns+=1
        try:
            stamp=datetime.fromisoformat(row['received'])
            if stamp.tzinfo is None:continue
            et=stamp.astimezone(ET)
            if et.date()==t.date() and et.hour*60+et.minute>=571 and 0<=(t-et).total_seconds()<=600 and row.get('status')=='OK':
                usable+=1
        except (ValueError,KeyError,TypeError):continue
    state='UNAVAILABLE' if not usable else 'PARTIAL' if usable<13 or not vol.get('intraday') else 'RECEIVING'
    return dict(state=state,received=usable,dns=dns,volatility=bool(vol.get('intraday')))

def panel(data):
    if not data or data.get('state')=='OUTSIDE COLLECTION':return ''
    color='#64392e' if data['state']=='UNAVAILABLE' else '#564221' if data['state']=='PARTIAL' else '#153f36'
    return (f'<section style="background:{color}"><h2>Data feed · {escape(data["state"])}</h2>'
            f'<p>{data["received"]}/13 recent chains · {data["dns"]} DNS errors · Volatility '
            +('available' if data['volatility'] else 'unavailable')+
            ' · Running workers alone cannot confirm valid pricing.</p></section>')

if __name__=='__main__':
    checks=connectivity()
    for name,result in checks.items():print(name,result)
    if any(x!='RESOLVED' for x in checks.values()):
        print('WARNING: DNS lookup failed. Check the connection. Missing prices remain unavailable.')
        raise SystemExit(1)
    print('DNS resolved. Check the dashboard for actual quote receipts.')

"""Local static dashboard. All observation fields are escaped before display."""
from html import escape
from math import isfinite
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
NAMES = "SPY QQQ AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO".split()


def e(value):
    return escape(str(value), quote=True) if value is not None else "—"


def num(v, fmt=",.0f"):
    try:
        x = float(v)
        if isfinite(x):
            return format(x, fmt)
    except (TypeError, ValueError):
        pass
    return "—"


def stamp(v):
    try:
        x = datetime.fromisoformat(v)
        if x.tzinfo:
            return x.astimezone(ET).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        pass
    return "—"



def heatmap(symbol, bands):
    levels=[level for level in (bands or []) if isinstance(level,dict)][:7]
    def amount(level,key):
        try:
            x=float(level.get(key))
            return x if isfinite(x) and x>=0 else None
        except (TypeError,ValueError):
            return None
    maximum=max([1]+[amount(l,k) or 0 for l in levels for k in ('call','put')])
    def tile(l,k):
        x=amount(l,k)
        if x is None:
            return '<span>-</span>'
        color='67,208,195' if k=='call' else '162,139,250'
        return f'<span style="background:rgba({color},{.04+.42*x/maximum:.3f})">{num(x)}</span>'
    body=''.join(f'<div class="bands">{tile(l,"put")}<b>{num(l.get("strike"),",.2f")}</b>{tile(l,"call")}</div>' for l in levels)
    if not levels:
        body='<p>Waiting for strike data</p>'
    return f'<article><h3>{e(symbol)}</h3><div class="bands"><small>Puts</small><small>Strike</small><small>Calls</small></div>{body}</article>'


def markets(market):
    comparison=activity=maps=''
    for ticker in ('SPY','QQQ','IWM'):
        x=market.get(ticker) or {}
        scan=x.get('scan') or {}
        status=x.get('status') or 'WAITING'
        ref='Market snapshot' if status=='OK' else str(status)
        reason='<p class="red">'+e(x['reason'])+'</p>' if x.get('reason') else ''
        comparison+=f'''<tr><td><b>{ticker}</b><p>{e(ref)}</p>{reason}</td>
<td>{num(x.get("spot"),",.2f")}<p>{stamp(x.get("spot_time"))}</p></td>
<td>{e(x.get("expiry"))}<p>{stamp(x.get("received"))}</p></td>
<td>{num(x.get("rows"))}</td><td>{num(x.get("call_volume"))}</td><td>{num(x.get("put_volume"))}</td>
<td>{num(x.get("valid_quotes"))}</td><td>{num(x.get("median_spread"),".1%")}</td></tr>'''
        for k in ('call','put'):
            side=scan.get(k) or {}
            state=side.get('status') or scan.get('status') or 'WAITING'
            cls='highlight' if state=='UNUSUAL' and status=='OK' else ''
            activity+=f'''<tr><td><b>{ticker} {k.title()}</b></td><td><span class="pill {cls}">{e(state)}</span></td>
<td>{num(scan.get("minutes"),".1f")}</td><td>{num(side.get("matched"))} / {num(side.get("eligible"))}</td>
<td>{num(side.get("change"),"+,.0f")}</td><td>{num(side.get("rate"),",.1f")}</td>
<td>{num(side.get("median"),",.1f")}</td><td>{num(side.get("threshold"),",.1f")}</td>
<td>{num(side.get("history"))}</td></tr>'''
        maps+=heatmap(ticker,x.get('oi_bands'))
    return f'''<section><div class="bar"><h2>ETF options overview</h2><small>Snapshot times in ET</small></div>
<div class="scroll"><table><thead><tr><th>ETF / source</th><th>Spot / as of</th><th>Expiry / received</th><th>Contracts</th><th>Call volume</th><th>Put volume</th><th>Valid quotes</th><th>Median spread</th></tr></thead><tbody>{comparison}</tbody></table></div>
<p>Reference prices can come from a prior session. Quotes may be delayed. Receipt time is local, and bid and ask timestamps are unverified.</p></section>
<section><div class="bar"><h2>Unusual volume</h2><small>Near spot &middot; observation only</small></div>
<div class="scroll"><table><thead><tr><th>ETF / side</th><th>Last scan</th><th>Min</th><th>Matched / eligible</th><th>Added</th><th>Rate</th><th>Median</th><th>Threshold</th><th>Prior days</th></tr></thead><tbody>{activity}</tbody></table></div>
<p>Rates measure contracts per minute for strikes within 2% of spot. The scanner needs 20 comparable prior sessions per side. Volume cannot identify buyer direction. Check the snapshot date above before interpreting a scan.</p></section>
<section><div class="bar"><h2>Open interest near spot</h2><small>Contracts by strike</small></div>
<div class="heat">{maps}</div>
<p>Shading scales to the largest displayed position in each ETF. Clearing dates are unverified. The paper risk check uses a separate frozen SPY snapshot.</p></section>'''


THEME='''
.workers{margin-top:15px}.workers summary{color:#b9cbe0;cursor:pointer;font-size:14px}
.workers .ticks{grid-template-columns:repeat(auto-fit,minmax(185px,1fr))}
.workers b{margin-top:3px;font-size:15px}
.rehearsal .grid{grid-template-columns:repeat(auto-fit,minmax(135px,1fr))}
.rehearsal .grid>div{padding:10px 14px}
.rehearsal .grid strong{font-size:21px;overflow-wrap:anywhere}
.rehearsal td,.rehearsal th{vertical-align:top}
.rehearsal td:nth-child(2),.rehearsal th:nth-child(2){text-align:left}
.rehearsal td:nth-child(2) p{white-space:normal;max-width:190px}
.rehearsal td:first-child,.rehearsal th:first-child{position:sticky;left:0;background:#101e2e;z-index:1}
.rehearsal td:nth-child(8){background:#1e3546}
@media(max-width:720px){.rehearsal .grid{grid-template-columns:repeat(2,minmax(0,1fr))}}

body{background:radial-gradient(ellipse at 70% 0,#13273d,transparent 40%),#09121c}
main{max-width:1270px}h1{font-weight:680}h3{margin:0 0 12px;font-size:15px}
section,.grid>div{background:#101e2e;border-color:#263b50;box-shadow:0 5px 12px #050b121f}
header{padding-bottom:10px;border-bottom:1px solid #294159;margin-bottom:18px}
.grid>div{border-top:2px solid #4a8899}
.pill{font-size:11px;font-weight:600;background:#1c334a;padding:3px 9px;border-radius:4px;color:#bad1e5}
.highlight{background:#4d361a;color:#ffcf8a}
.heat{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin-top:15px}
.bands{display:grid;grid-template-columns:repeat(3,1fr);text-align:center;align-items:center;font-size:12px;gap:2px;margin-bottom:2px}
.bands span,.bands b{border-radius:3px;padding:5px 0}.bands b{background:#1b3045}
.bands small{color:#bed4ec;font-size:10px;margin-bottom:5px}
.bands small:first-child{color:#c3b1fc}.bands small:last-child{color:#7de4d9}
.stock-panel td:first-child,.stock-panel th:first-child{position:sticky;left:0;background:#101e2e;z-index:1}.stock-panel td{vertical-align:top}.stock-panel td:nth-child(3){color:#bfe4f4}.stock-panel .scroll{margin-top:8px}.stock-panel td p{max-width:180px}#stale:not([hidden])~.stock-panel .stock-live{visibility:hidden}
tbody tr:hover{background:#203347}td p{font-size:11px;margin:2px 0 0}
@media(max-width:800px){.heat{grid-template-columns:1fr}main{padding:18px 3%}section{padding:13px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.grid>div{padding:10px}.grid strong{font-size:20px}.ticks{grid-template-columns:repeat(auto-fit,minmax(83px,1fr))}}
'''

STOCK_NAMES = 'NVDA AMD AVGO MU MSFT AAPL GOOGL TSLA AMZN META'.split()


def stock_panel(stocks):
    def scan_badge(side, live):
        state=side.get('status','WAITING') if live else 'WAITING'
        sessions=side.get('history') if live else None
        ready=isinstance(sessions,(float,int)) and sessions>=20
        if state in ('UNUSUAL','NORMAL') and not ready:
            state='LEARNING'
        color='highlight' if state=='UNUSUAL' else ''
        return f'<td><span class="pill {color}">{e(state)}</span><p>{num(sessions)} prior days</p></td>'
    body=''
    ready_count=0
    for ticker in STOCK_NAMES:
        x=stocks.get(ticker) or {}
        h=x.get('health') or {}
        scan=x.get('scan') or {}
        status=x.get('status','WAITING')
        live=status=='OK' and h.get('status') not in ('STALE','CLOSED','MISSING') and (x.get('valid_quotes') or 0)>0
        ready_count+=int(live)
        inventory=x.get('rows')
        valid=x.get('valid_quotes')
        reason=e(x['reason']) if x.get('reason') else ''
        def current(key,fmt='.2f'):
            return num(x.get(key),fmt) if live else '&mdash;'
        body+=f'''<tr>
<td><b>{ticker}</b><p>{e(status)}</p><p class="red">{reason}</p></td>
<td>{e(x.get('expiry'))}<p>{stamp(x.get('received'))} ET</p></td>
<td>{num(x.get('excess_bp'),'+.1f')}<p>{e(x.get('date'))}</p></td>
<td>{num(x.get('rv20'),'.2f')}<p class="stock-live">{current('atm_iv')} IV</p></td>
<td class="stock-live">{current('iv_gap','+.2f')}<p>{current('median_spread','.1%')} spread</p></td>
<td class="stock-live">{current('rank',',.0f')}<p>{current('liquid_share','.1%')} liquid</p></td>
<td>{num(valid)} / {num(inventory)}<p>{num(h.get('age_minutes'),'.1f')} min old</p></td>
{scan_badge(scan.get('call') or {},live)}{scan_badge(scan.get('put') or {},live)}
<td>{e(x.get('earnings'))}<p>{e(x.get('earnings_status','Unknown'))}</p></td>
<td>{num(h.get('completed'))} / {num(h.get('expected'))}<p>{e(h.get('status','WAITING'))}</p></td>
</tr>'''
    return f'''<section class="stock-panel"><div class="bar"><h2>Stock options</h2><small>{ready_count} / {len(STOCK_NAMES)} with usable market quotes</small></div>
    <p>Activity is observational. Each side needs 20 comparable prior sessions. A missing earnings date leaves event risk unknown.</p>
    <div class="scroll"><table><thead><tr><th>Stock</th><th>Expiry / snapshot</th><th>vs SPY (bp)</th><th>RV20 / ATM IV</th><th>IV gap / spread</th><th>Liquidity rank</th><th>Valid / total</th><th>Call scan</th><th>Put scan</th><th>Earnings</th><th>Slots / due</th></tr></thead>
    <tbody>{body}</tbody></table></div>
    <p>Prior close divergence measures the one-day stock return less SPY. RV20 and IV use annualized volatility points. Their difference compares different horizons. Rank reflects quote liquidity only. Volume cannot establish trade direction.</p></section>'''


def risk_context(r):
    vol=r.get('vol') or {}
    a=vol.get('daily') or {}
    m=vol.get('intraday') or {}
    health=r.get('health') or {}
    signals=[('VIX',a.get('vix')),('VIX3M',a.get('vix3m')),('VIX / VIX3M',a.get('ratio')),('SPY RV 5d',a.get('rv5')),('SPY RV 20d',a.get('rv20')),('VIX minus RV20',a.get('gap'))]
    tiles=''.join(f'<div class="ticker">{k}<b>{num(x,".3f" if k=="VIX / VIX3M" else ".2f")}</b></div>' for k,x in signals)
    table=''
    for name in ['SPY','QQQ','IWM']:
        h=(health.get('symbols') or {}).get(name,{})
        vals=[name,h.get('status'),h.get('premarket'),h.get('completed'),h.get('expected'),h.get('missing'),h.get('invalid'),h.get('duplicates'),h.get('valid_quotes'),num(h.get('age_minutes'),'.1f')]
        table+='<tr>'+''.join('<td>'+e(x)+'</td>' for x in vals)+'</tr>'
    notes=[str(x) for x in [vol.get('error'),health.get('error'),*vol.get('issues',[])] if x]
    return f"""<section><div class="bar"><h2>Volatility · prior close {e(a.get('date'))}</h2><small>{e(a.get('state','Unavailable'))}</small></div>
    <div class="ticks">{tiles}</div><p>Annualized volatility points except for the ratio. RV uses realized SPY close returns. No change to paper decisions.</p>
    <p>Aligned intraday minute · {stamp(m.get('bar'))} ET &nbsp; VIX {num(m.get('vix'),'.2f')} &nbsp; VIX3M {num(m.get('vix3m'),'.2f')} &nbsp; Ratio {num(m.get('ratio'),'.3f')}</p>
    <p class="red">{e(' · '.join(notes))}</p></section>
    <section><div class="bar"><h2>Collection health</h2><small>{e(health.get('status','Unknown'))} · {num(health.get('scheduled'))} slots per ETF</small></div>
    <div class="scroll"><table><thead><tr><th>ETF</th><th>Status</th><th>Pre-open</th><th>Captured</th><th>Due</th><th>Missed</th><th>Invalid</th><th>Extra</th><th>Quotes</th><th>Age min</th></tr></thead><tbody>{table}</tbody></table></div>
    <p>Captured counts due regular-session slots. Quotes counts usable bid and ask pairs in the latest regular snapshot. Pre-open records do not count toward coverage.</p></section>"""

def worker_summary(data):
    data=data or {}
    cards=[]
    for key,label in [('collector','ETF chains'),('stock_worker','Stock chains'),('volatility','Volatility')]:
        worker=(data.get('workers') or {}).get(key) or {}
        status=worker.get('state') or 'UNKNOWN'
        css='green' if status=='RUNNING' else 'red' if status in ('BACKOFF','EXHAUSTED') else ''
        reason=f'<p class="red">{e(worker["reason"])}</p>' if worker.get('reason') else ''
        cards.append(f"""<div class="ticker"><small>{label}</small><b class="{css}">{e(status)}</b>
        <p>Heartbeat {num(worker.get('age_seconds'))} s ago &middot; Restarts {num(worker.get('restarts'))}</p>{reason}</div>""")
    return f"""<details class="workers" open><summary>Worker health &middot; {e(data.get('mode','Unknown'))} &middot; {e(data.get('state','UNKNOWN'))}</summary>
    <div class="ticks">{''.join(cards)}</div></details>"""


from comparison import comparison_panel
from desk import panel as desk_panel
from regime import panel as regime_panel
from lab import panel as lab_panel
from feed_check import panel as feed_panel

def rehearsal(sim):
    sim=sim or {}
    def quote(v):
        if isinstance(v,str):
            parsed=stamp(v)
            return parsed[11:] if len(parsed)==19 else e(v)
        return num(v,',.2f')
    def outcome(v):
        return num(v,'+,.2f')
    body=''
    for x in sim.get('rows') or []:
        status=str(x.get('status') or 'UNKNOWN')
        done=status.upper()=='CLOSED'
        reason=f'<p>{e(x["reason"])}</p>' if x.get('reason') else ''
        if x.get('replay'):reason+='<p>Reconstructed</p>'
        body+=f"""<tr><td><b>{e(x.get('symbol'))}</b><p>{e(x.get('expiry'))}</p></td>
        <td><span class="pill">{e(status)}</span>{reason}</td>
        <td>{quote(x.get('entry'))}<p>{quote(x.get('exit'))}</p></td>
        <td>{num(x.get('debit'),',.2f')}</td>
        <td>{num(x.get('max_loss'),',.2f')}<p>{num(x.get('max_gain'),',.2f')}</p></td>
        <td>{outcome(x.get('mid') if done else None)}</td>
        <td>{num(x.get('cost') if done else None,',.2f')}</td>
        <td><b>{outcome(x.get('net') if done else None)}</b></td>
        <td>{num(x.get('delta'),'+.3f')}<p>{num(x.get('gamma'),'+.4f')}</p></td>
        <td>{num(x.get('theta'),'+.3f')}<p>{num(x.get('vega'),'+.3f')}</p></td></tr>"""
    state='UNKNOWN' if sim.get('error') else sim.get('status','WAITING')
    error=f'<p class="red">{e(sim["error"])}</p>' if sim.get('error') else ''
    if not body:
        body='<tr><td colspan="10">No simulated positions available.</td></tr>'
    stats=[('Closed',num(sim.get('closed'))),('Open',num(sim.get('open'))),
           ('Skipped',num(sim.get('skipped'))),('Unpriced',num(sim.get('unpriced'))),
           ('Closed net ($)',outcome(sim.get('net') if sim.get('closed') else None)),
           ('Stress net ($)',outcome(sim.get('stress') if sim.get('closed') or sim.get('unpriced') else None))]
    counts=''.join(f'<div><small>{label}</small><strong>{value}</strong></div>' for label,value in stats)
    return f"""<section class="rehearsal">
    <div class="bar"><h2>Execution rehearsal</h2><small>{e(sim.get('date'))} &middot; {e(state)}</small></div>{error}
    <p>One hypothetical bullish call debit spread per symbol. Select at 10:31 ET, enter at 10:36 and exit at 11:36. No orders sent.</p>
    <div class="grid">{counts}</div>
    <div class="scroll"><table><thead><tr><th>Symbol<br>Expiry</th><th>Status</th><th>Entry<br>Exit</th><th>Debit</th><th>Max loss<br>Max gain</th>
    <th>Mid P&amp;L</th><th>Cost</th><th>Net P&amp;L</th><th>Delta<br>Gamma</th><th>Theta<br>Vega</th></tr></thead>
    <tbody>{body}</tbody></table></div>
    <p>Closed net sums completed positions. Stress net assumes maximum loss on unpriced exits.</p>
    <p>USD per spread. Quote-based estimates cannot verify fills or displayed size. Greeks are estimated per spread. A missing exit leaves P&amp;L unscored.</p></section>"""


def render(r):
    market = r.get("market") or {}
    o = market.get("SPY") or r.get("options") or {}
    b = r.get("books") or {}
    oi = r.get("oi") or {}
    totals = r.get("chain_totals") or {}
    rets = r.get("returns_bp") or {}
    flag = r.get("flag")
    warning = "Elevated" if flag is True else "No flag" if flag is False else "Unknown"
    def metric(label, value, note):
        return f'<div><small>{label}</small><strong>{value}</strong><p>{note}</p></div>'
    def row(*values):
        return "<tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>"
    breadth = ""
    for name in NAMES:
        val = num(rets.get(name), "+.2f")
        color = "red" if val.startswith("-") else "green" if val.startswith("+") else ""
        breadth += f'<div class="ticker">{name}<b class="{color}">{val}</b></div>'
    chain = ""
    for symbol in ('SPY','QQQ','IWM'):
        options=market.get(symbol) or (o if symbol=='SPY' else {})
        for side in ("call", "put"):
            x = options.get("atm_" + side) or {}
            if x.get("spread") is None or options.get("status")!='OK':
                x = {"strike": x.get("strike")}
            chain += row(symbol,side.title(), num(x.get("strike"), ".2f"),
                         num(x.get("bid"), ".2f"), num(x.get("ask"), ".2f"),
                         num(x.get("iv"), ".1%"), num(x.get("spread"), ".1%"),
                         *(num(x.get(k), "+.4f") for k in ("delta","gamma","theta","vega")))
    books = "".join(row(label, num(b.get(k), "+,.2f")) for k,label in
                    (("A","A · Original basket"),("B","B · Skip on flag"),("C","C · Half on flag"),
                     ("B_constant","B · Constant exposure"),("C_constant","C · Constant exposure")))
    errors = [e(x) for x in [r.get("error"), r.get("reason"), b.get("error"), o.get("reason")] if x]
    messages = '<p class="red">' + " · ".join(errors) + "</p>" if errors else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="30">
<title>US options monitor | Paper V13.2</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#0b1522;color:#edf4fa;font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}}
main{{max-width:1120px;margin:auto;padding:32px 4%}}header,.bar{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}
h1,h2,p{{margin:0}}h1{{font-size:clamp(24px,4vw,34px);letter-spacing:-.04em}}h2{{font-size:17px}}small,.tag{{font-size:11px;letter-spacing:.09em;text-transform:uppercase;font-weight:700;color:#a7bfd5}}
p{{color:#b4c6da;font-size:13px;margin-top:6px;overflow-wrap:anywhere}}section,.grid>div{{border:1px solid #284056;background:#111f30;border-radius:14px;padding:18px}}
section,.grid{{margin-top:16px}}.grid,.ticks{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}}
.ticks{{grid-template-columns:repeat(auto-fit,minmax(106px,1fr));margin-top:14px}}.ticker{{background:#192c40;padding:10px;border-radius:8px;font-size:13px}}b,strong{{display:block}}strong{{font-size:25px;font-weight:650;margin-top:4px}}
.green{{color:#6fe1c3}}.red{{color:#ffac99}}.tag{{display:inline-block;background:#253950;color:#c9e5ff;border-radius:8px;padding:7px 10px}}
#stale{{background:#64392e;color:#ffe9de;padding:12px;border-radius:8px;margin:12px 0}}.scroll{{overflow:auto}}
table{{width:100%;border-collapse:collapse;white-space:nowrap;margin:10px 0}}td,th{{font-size:13px;padding:9px 8px;text-align:right;border-bottom:1px solid #293e54}}th{{color:#afc4d7;font-weight:500}}td:first-child,th:first-child{{text-align:left}}
footer{{margin:18px 0;color:#8ea9c2;font-size:12px}}
{THEME}</style></head><body><main>
<header><div><small class="green">US equities · Paper only · No orders</small><h1>US options monitor · V13.2</h1></div>
<div><span class="tag" id="state">{e(r.get('state','UNKNOWN'))}</span><p>Updated <time id="ts">{stamp(r.get('time'))}</time> ET</p></div></header>
<div hidden id="stale">Stale snapshot · Readings below are historical.</div>{messages}
{feed_panel(r.get('feed'))}
{worker_summary(r.get("supervision"))}
{lab_panel(r.get('lab'))}
{regime_panel(r.get('selector'))}
{desk_panel(r.get('desk'))}
{comparison_panel(r.get('comparison'))}
<h2>V6 baseline</h2>
{rehearsal(r.get("simulation"))}
{risk_context(r)}
{stock_panel(r.get('stocks') or {})}
{markets(market)}
<h2 style="margin-top:30px">LAST30 paper check</h2>
<div class="grid">
{metric("Risk check",warning,"Preview until 15:55 ET")}
{metric("Decliners",num(r.get("count"))+" / 11","30-minute price change")}
{metric("Near-strike put / call",num(r.get("ratio"),".2f"),num(r.get("puts"))+" puts · "+num(r.get("calls"))+" calls")}
{metric("SPY price",num(r.get("spot"),",.2f"),"Bar ending after "+e(r.get("asof"))+" ET")}
</div>
<section><div class="bar"><h2>Market breadth</h2><small>30-minute returns · basis points</small></div>
<div class="ticks">{breadth}</div>
<p>The flag requires SPY and QQQ down, at least eight decliners and near-strike put open interest at least 1.5 times call open interest.</p></section>
<section><div class="bar"><h2>SPY open interest</h2><small>Expiry {e(oi.get('expiry'))}</small></div>
<p>Full chain · {num(totals.get('call'))} calls · {num(totals.get('put'))} puts · {num(r.get('chain_rows'))} records</p>
<p>Received {stamp(oi.get('received'))} ET. Clearing date unverified. Open interest alone cannot identify buyer direction.</p></section>
<section><div class="bar"><h2>SPY option activity</h2><small>{e(o.get('status','Waiting'))} · Expiry {e(o.get('expiry'))}</small></div>
<p>Snapshot {stamp(o.get('received'))} ET · Comparison {stamp(o.get('previous'))} ET</p>
<p>Option reference price {num(o.get('spot'),',.2f')} · Spot timestamp {stamp(o.get('spot_time'))} ET</p>
{('<p class=red>No valid two-sided SPY quotes. SPY model readings withheld.</p>' if o.get('valid_quotes')==0 else '')}
<div class="scroll"><table><thead><tr><th>Side</th><th>Dated volume</th><th>Volume change</th><th>Matched contracts</th></tr></thead><tbody>
{''.join(row(s.title(),num(o.get(s+'_volume')),num(o.get(s+'_change'),'+,.0f'),num(o.get(s+'_matched'))) for s in ('call','put'))}
</tbody></table></div>
<p>Median spread {num(o.get('median_spread'),'.1%')} · {num(o.get('liquid'))} of {num(o.get('valid_quotes'))} valid quotes within 20% of midpoint · {num(o.get('resets'))} volume resets</p>
</section><section><h2>ETF nearest strikes · estimated Greeks</h2>
<div class="scroll"><table><thead><tr><th>ETF</th><th>Side</th><th>Strike</th><th>Bid</th><th>Ask</th><th>IV</th><th>Spread</th><th>Delta</th><th>Gamma</th><th>Theta</th><th>Vega</th></tr></thead><tbody>{chain}</tbody></table></div>
<p>European model with zero rates and dividends, per share. Theta per day and vega per volatility point. Yahoo quotes can be delayed. Dated volume uses same-session trade records. Execution quality is unverified.</p></section>
<section><div class="bar"><h2>Next-session outcomes</h2><small>Forward paper comparison</small></div>
<p>{num(b.get('n'))} matched nights · {num(b.get('flagged'))} flagged · {num(b.get('pending'))} pending · {num(b.get('unknown'))} unknown</p>
<table><thead><tr><th>Book</th><th>Net sum (bp)</th></tr></thead><tbody>{books}</tbody></table>
<p>Simple cumulative sum of matched overnight returns after costs. Unknown OI excluded. No strategy promotion from this screen.</p></section>
<footer>All times Eastern · Dashboard reloads every 30 seconds · A dash means unavailable.</footer></main>
<script>
function check(){{
 const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}}).formatToParts(new Date()).map(x=>[x.type,x.value]));
 const t=document.querySelector('#ts').textContent, day=[parts.year,parts.month,parts.day].join('-');
 const seconds=v=>v.split(':').reduce((a,x)=>a*60+Number(x),0);
 const now=seconds([parts.hour,parts.minute,parts.second].join(':'));
 const stale=t.slice(0,10)!==day || (now-seconds(t.slice(11))>150);
 document.querySelector('#stale').hidden=!stale;
 if(stale)document.querySelector('#state').textContent='STALE';
}}
check();setInterval(check,5000);
</script></body></html>"""

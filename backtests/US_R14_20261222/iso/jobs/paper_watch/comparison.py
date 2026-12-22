"""Paired, cost-inclusive spread diagnostics. No broker or model clients."""
import csv
from html import escape
from io import StringIO
from simulator import ticket
from source import save

def pair(call, put):
    row = dict(symbol=call['symbol'], call=call['status'], put=put['status'],
               call_reason=call.get('reason'), put_reason=put.get('reason'),
               reconstructed=call.get('replay') or put.get('replay', False),
               bull=None, bear=None, combined=None, combined_cost=None)
    if call['status'] != 'CLOSED' or put['status'] != 'CLOSED':
        row['sample'] = 'Incomplete'
    elif any(not call.get(k) or call[k] != put.get(k)
             for k in ('symbol','signal','entry','exit','expiry')):
        row['sample'] = 'Unmatched'
    else:
        row.update(sample='Replay' if row['reconstructed'] else 'Forward',
                   bull=call['net'], bear=put['net'],
                   combined=round(call['net']+put['net'],6),
                   combined_cost=round(call['cost']+put['cost'],6))
    return row

def compare(root, t, simulation):
    rows = []
    for call in simulation['rows']:
        try:
            put = ticket(root,call['symbol'],t,'put')
            rows.append(pair(call, put))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            rows.append(pair(call, dict(status='ERROR', reason=type(exc).__name__)))
    result = dict(rows=rows, date=str(t.date()))
    if rows:
        out = StringIO(newline='')
        writer = csv.DictWriter(out, fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        try:
            save(root/f'comparison_{t.date()}.csv',out.getvalue())
        except OSError:
            result['warning'] = 'CSV busy or unavailable. Retrying on next refresh.'
    return result

def comparison_panel(data):
    data = data or {}
    rows = data.get('rows',[])
    matched = [r for r in rows if r['sample']=='Forward']
    def cash(x):
        return '—' if x is None else f'{x:+,.2f}'
    def tr(values):
        return '<tr>'+''.join(f'<td>{escape(str(x))}</td>' for x in values)+'</tr>'
    body = ''.join(tr([r[k] for k in ('symbol','call','put','sample')]+
                      [cash(r[k]) for k in ('bull','bear','combined')]) for r in rows)
    if matched:
        body += tr(['Forward total','','',len(matched)]+
                   [cash(sum(r[k] for r in matched)) for k in ('bull','bear','combined')])
    warning = escape(str(data.get('error') or data.get('warning') or ''))
    return f"""<section><h2>Matched paper spreads · {len(matched)} forward pairs</h2>
    <p>Local Python · No AI credits required · USD after costs · Cash benchmark $0</p>
    <div class="scroll"><table><thead><tr><th>Symbol</th><th>Call</th><th>Put</th><th>Sample</th>
    <th>Bull call</th><th>Bear put</th><th>Both spreads</th></tr></thead><tbody>{body}</tbody></table></div>
    <p>Both spreads uses two positions. Dollar results have different risk. Missing prices are excluded.
    Replay rows are excluded from forward totals. {warning}</p></section>"""

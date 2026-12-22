#!/usr/bin/env python3
"""LAST30 overnight dip-buy — forward paper log (PAPER ONLY, no orders).

Spec: strategies/last30_overnight_spec.md
Runs after the US close (cron 03:00 IST Tue-Sat). For each of the validated 11 symbols:
  1. fetch the last ~7 days of 1-minute RTH bars from LSE (us_stocks)
  2. settle pending paper trades at the next session's 09:30 open:
        pnl = open / entry_close - 1 - 0.0002 (2bp round-trip cost)
  3. compute R30 = close(15:59) / close(15:29) - 1 on the latest session;
     if R30 < 0 -> new pending paper trade: buy at the 15:59 close, sell next open
State: jobs/last30_state.json ; ledger: logs/last30_trades.jsonl
"""
from __future__ import annotations

import os as _os
import sys as _sys
try:
    import pandas  # noqa: F401
except Exception:
    _py = r"C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
    if _os.path.exists(_py):
        import subprocess as _sp
        raise SystemExit(_sp.run([_py, _os.path.abspath(__file__)] + _sys.argv[1:]).returncode)
    raise


import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")          # when run from HERMES_HOME/scripts
sys.path.insert(0, str(HERE / "data"))
sys.path.insert(0, str(HERE / "jobs"))
sys.path.insert(0, str(HERE))

from lse_client import export  # noqa: E402

STATE = HERE / "jobs" / "last30_state.json"
LEDGER = HERE / "logs" / "last30_trades.jsonl"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO"]  # validated 11-name scope (backtests/last30_12names_report)
COST = 0.0002
ET = timezone(timedelta(hours=-5))
IST = timezone(timedelta(hours=5, minutes=30))
MIN0 = 570


def notify(text: str) -> None:
    try:
        from discord_send import post
        post(text)
    except Exception as err:
        print("discord ERR", repr(err)[:120])


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"pending": [], "done": []}


def save_state(st):
    STATE.write_text(json.dumps(st, indent=1))


def fetch(sym, dfrom, dto):
    body, _ = export("us_stocks", sym, "1m", dfrom, dto, fmt="parquet")
    d = pd.read_parquet(io.BytesIO(body))
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= MIN0) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d["idx"] = (d.et.dt.hour * 60 + d.et.dt.minute - MIN0).astype(int)
    return d.sort_values("et").reset_index(drop=True)



from zoneinfo import ZoneInfo
from datetime import date
import subprocess, math, tempfile, msvcrt, importlib.util
ET=ZoneInfo('America/New_York')
_spec=importlib.util.spec_from_file_location('_us_session',HERE/'jobs/paper_watch/books.py')
_sessions=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_sessions)

def bounded_fetch(sym, start, end):
    # Run the existing single-provider request in a disposable child with a hard deadline.
    with tempfile.TemporaryDirectory() as folder:
        dst=Path(folder)/'bars.parquet'
        r=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--bars',sym,start,end,str(dst)],
                         capture_output=True,timeout=75)
        if r.returncode==42:raise RuntimeError('Provider quota or rate limit. No partial batch committed.')
        if r.returncode:raise RuntimeError('Data worker failed for '+sym)
        return pd.read_parquet(dst)

def exact(d, day, slot, field):
    target=datetime.fromisoformat(day).replace(hour=(570+slot)//60,minute=(570+slot)%60,tzinfo=ET)
    rows=d.loc[d.et==target,field]
    if len(rows)!=1:return None
    x=float(rows.iloc[0])
    return x if math.isfinite(x) and x>0 else None

def atomic(path,value):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        json.dump(value,f,indent=1,allow_nan=False)
        f.flush()
        _os.fsync(f.fileno())
    try:_os.replace(f.name,path)
    finally:Path(f.name).unlink(missing_ok=True)

def run_batch():
    now_et=datetime.now(ET)
    day=now_et.date()
    if not _sessions.close(day) or now_et.hour<16:return
    last=str(day)
    pending_file=STATE.with_suffix('.transaction')
    def commit(batch):
        ledger=LEDGER.read_text(encoding='utf8') if LEDGER.exists() else ''
        existing={}
        for line in ledger.splitlines():
            if line.strip():
                row=json.loads(line)
                k=(row['symbol'],row['date'],row['status'])
                if k in existing:raise ValueError('Duplicate ledger key')
                existing[k]=row
        additions=[]
        for rec in batch['events']:
            k=(rec['symbol'],rec['date'],rec['status'])
            if k in existing:
                if existing[k]!=rec:raise ValueError('Ledger conflict')
                continue
            additions.append(json.dumps(rec,allow_nan=False))
            existing[k]=rec
        if additions:
            with tempfile.NamedTemporaryFile('w',dir=LEDGER.parent,delete=False,encoding='utf8') as fh:
                fh.write(ledger.rstrip()+'\n' if ledger.strip() else '')
                fh.write('\n'.join(additions)+'\n')
                fh.flush()
                _os.fsync(fh.fileno())
            try:_os.replace(fh.name,LEDGER)
            finally:Path(fh.name).unlink(missing_ok=True)
        atomic(STATE,batch['state'])
        pending_file.unlink(missing_ok=True)
    if pending_file.exists():commit(json.loads(pending_file.read_text()))
    st=load_state()
    events=[]
    signals=[]
    missing=[]
    for sym in SYMS:
        d=bounded_fetch(sym,str(day-timedelta(days=8)),last)
        for p in list(st['pending']):
            if p['symbol']!=sym:continue
            nd=_sessions.following(date.fromisoformat(p['date']))
            if nd>day:continue
            opening=exact(d,str(nd),0,'open')
            if opening is None:
                missing.append(sym+' '+str(nd)+' open')
                continue
            rec=dict(p,settle_date=str(nd),exit_open=round(opening,4),
                     pnl_pct=round((opening/p['entry_close']-1-COST)*100,4),status='closed')
            events.append(rec)
            st['done'].append(rec)
            st['pending'].remove(p)
        if _sessions.close(day)!=960:continue
        a=exact(d,last,359,'close')
        b=exact(d,last,389,'close')
        if a is None or b is None:
            missing.append(sym+' closing bars')
            continue
        r30=b/a-1
        if r30<0 and not any(p['symbol']==sym and p['date']==last for p in st['pending']+st['done']):
            signals.append(dict(symbol=sym,date=last,r30=round(r30*100,4),entry_close=round(b,4),
                             status='pending',deep=bool(r30<=-.005),abs_r30=round(abs(r30)*100,3)))
    if missing:raise RuntimeError('Batch not committed. Missing exact data: '+', '.join(missing))
    n=len(signals)
    for x in signals:
        x.update(n_signals=n,guard='BROAD NIGHT' if n>=8 else 'SINGLE NAME' if n==1 else 'NORMAL')
    st['pending'].extend(signals)
    st['done']=st['done'][-200:]
    if not events and not signals:
        print('No new paper events')
        return
    batch=dict(events=events+signals,state=st)
    atomic(pending_file,batch)
    commit(batch)
    for rec in events:
        notify('LAST30 PAPER CLOSE '+rec['symbol']+' '+rec['date']+' -> '+rec['settle_date']+' net '+str(rec['pnl_pct'])+'%')
    if signals:
        notify('LAST30 PAPER OPEN '+last+' | '+signals[0]['guard']+' | '+', '.join(x['symbol']+' '+str(x['entry_close']) for x in signals))

if __name__=='__main__':
    if sys.argv[1:2]==['--bars']:
        try:fetch(*sys.argv[2:5]).to_parquet(sys.argv[5],index=False)
        except Exception as e:
            raise SystemExit(42 if '429' in str(e) or 'quota' in str(e).lower() else 1)
    else:
        with STATE.with_suffix('.lock').open('a+b') as guard:
            msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
            run_batch()

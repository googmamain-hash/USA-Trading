"""Stage 3 audit — saved receipts, VIX/VIX3M availability, stale/future timestamps,
LAST30 timeout, 09:40 capture failure (sanitized local evidence only; read-only).

Run: venv python stage3_audit.py  -> stage3_audit.txt / stage3_audit.json
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path("C:/USA Trading")
OUT = Path(__file__).resolve().parent
HERMES = Path.home() / "AppData/Local/hermes"
FEED = Path("C:/Users/HOME/Documents/Codex/2026-12-21/new-chat-3/FeedReview")
L = []
J = {}


def P(*a):
    s = " ".join(str(x) for x in a)
    L.append(s)
    print(s)


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    now_utc = datetime.now()
    P("audit generated:", now_utc.strftime("%Y-%m-%d %H:%M:%S"), "(local clock)")

    # ---------- 1. VIX / VIX3M daily availability ----------
    spy = pd.read_parquet(ROOT / "data/underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].assign(date=lambda x: pd.to_datetime(x.date))
    sdates = pd.DatetimeIndex(sorted(spy.date.unique()))
    vix = pd.read_parquet(ROOT / "data/spx_vix_daily.parquet")
    v3 = pd.read_parquet(ROOT / "data/vix3m_daily.parquet")
    for d in (vix, v3):
        d["date"] = pd.to_datetime(d["date"])
    V = {}
    for nm, d, col in (("vix_daily", vix, "vix"), ("vix3m_daily", v3, "vix3m")):
        ds = pd.DatetimeIndex(d.date)
        miss = sdates.difference(ds)
        V[nm] = dict(rows=len(d), first=str(ds.min().date()), last=str(ds.max().date()), dup=int(ds.duplicated().sum()),
                     null=int(d[col].isna().sum()), missing_vs_spy=int(len(miss)),
                     future_dates=int((ds > pd.Timestamp(now_utc.date())).sum()),
                     last_value=float(d.sort_values("date")[col].iloc[-1]))
        P(nm, V[nm])
    P("SPY calendar last session in daily data:", str(sdates.max().date()),
      "| VIX files lag (sessions) vs SPY:", int(sdates.max() > vix.date.max()))
    # VIX3M vs VIX same-date alignment
    mg = vix[["date", "vix"]].merge(v3, on="date", how="outer")
    P("vix/vix3m alignment: mismatched dates:", int(mg.isna().any(axis=1).sum()),
      "| last pair:", mg.dropna().tail(1).round(2).to_dict("records"))
    J["vix"] = V

    # ---------- 2. paper_watch current state files (read-only) ----------
    pw = ROOT / "jobs/paper_watch"
    S = {}
    if (pw / "vol_latest.json").exists():
        v = read_json(pw / "vol_latest.json")
        # sanitize: keep only structural fields
        S["vol_latest"] = dict(requested=v.get("requested"), received=v.get("received"),
                               daily_date=(v.get("daily") or {}).get("date"),
                               daily_state=(v.get("daily") or {}).get("state"),
                               daily_vix=(v.get("daily") or {}).get("vix"),
                               daily_vix3m=(v.get("daily") or {}).get("vix3m"),
                               intraday_keys=list((v.get("intraday") or {}).keys()),
                               issues=v.get("issues"))
        P("paper_watch vol_latest:", S["vol_latest"])
    for nm in ("regime_2026-12-21.json", "regime_result_2026-12-21.json"):
        if (pw / nm).exists():
            S[nm] = read_json(pw / nm)
            P(nm, S[nm])
    # intraday vol journal: how many readings had usable intraday pairs
    vl = pw / "vol_2026-12-21.jsonl"
    if vl.exists():
        rows = [json.loads(x) for x in vl.read_text(encoding="utf-8").splitlines() if x.strip()]
        intra = sum(1 for r in rows if (r.get("intraday") or {}))
        S["vol_journal_2026-12-21"] = dict(readings=len(rows), with_intraday=intra,
                                          issues_top=pd.Series([str(r.get("issues")) for r in rows]).value_counts().head(3).to_dict())
        P("vol journal 2026-12-21:", S["vol_journal_2026-12-21"])
    J["paper_watch_state"] = S

    # ---------- 3. FeedReview SPY receipts ----------
    recs = sorted((FEED / "receipts").glob("*SPY*.json"))
    R = dict(n_receipts=len(recs))
    if recs:
        ctime, prim, alt, idxerr, staleness, future_lbl = [], pd.Series(dtype=int), pd.Series(dtype=int), 0, [], 0
        for f in recs:
            d = read_json(f)
            ct = pd.Timestamp(d["chain_time"])
            ctime.append(ct)
            if d.get("index_error"):
                idxerr += 1
            for side in (d.get("sides") or {}).values():
                p = side.get("primary")
                a = side.get("alternate")
                prim = pd.concat([prim, pd.Series([str(p)])]) if isinstance(p, str) else prim
                alt = pd.concat([alt, pd.Series([str(a)])]) if isinstance(a, str) else alt
            for k, vv in (d.get("yahoo_volatility") or {}).items():
                lab = pd.Timestamp(vv.get("last_completed_label"))
                staleness.append((ct - lab).total_seconds())
                if lab > ct:
                    future_lbl += 1
        R.update(chain_time_min=str(min(ctime)), chain_time_max=str(max(ctime)), index_error_count=idxerr,
                 primary_counts=prim.value_counts().to_dict(), alternate_counts=alt.value_counts().to_dict(),
                 yahoo_index_label_staleness_s=dict(min=float(min(staleness)), median=float(pd.Series(staleness).median()),
                                                   max=float(max(staleness))),
                 yahoo_future_labels=int(future_lbl))
        P("FeedReview receipts:", {k: R[k] for k in ("n_receipts", "chain_time_min", "chain_time_max", "index_error_count", "primary_counts", "alternate_counts")})
        P("  yahoo index label staleness (s):", R["yahoo_index_label_staleness_s"], "| future labels:", future_lbl)
    summ = FEED / "receipts/2026-12-21_summary.json"
    if summ.exists():
        R["summary"] = read_json(summ)
        P("FeedReview summary json:", R["summary"])
    aud = FEED / "audit_summary.txt"
    if aud.exists():
        R["audit_summary_head"] = aud.read_text(encoding="utf-8").splitlines()[-6:]
        P("audit_summary tail:", R["audit_summary_head"])
    J["feed_receipts"] = R

    # ---------- 4. cron / scheduler evidence (sanitized) ----------
    cj = read_json(HERMES / "cron/jobs.json")["jobs"]
    want = ["061ee59e0125", "59c8727ab6b5", "dfd89e5c18b8", "380180734503"]
    C = {}
    for j in cj:
        if j.get("id") not in want:
            continue
        err = str(j.get("last_error") or "")
        C[j["id"]] = dict(name=j.get("name"), script=j.get("script"), no_agent=j.get("no_agent"),
                          enabled=j.get("enabled"), expr=(j.get("schedule") or {}).get("expr"),
                          last_run_at=j.get("last_run_at"), last_status=j.get("last_status"),
                          next_run_at=j.get("next_run_at"), error_class=err[:140].replace("\n", " "))
        P("cron", j["id"], {k: C[j["id"]][k] for k in ("name", "script", "last_run_at", "last_status", "next_run_at")}, "| err:", C[j["id"]]["error_class"][:110])
    J["cron"] = C
    odir = HERMES / "cron/output"
    files = {}
    for jid in want:
        files[jid] = sorted(x.name for x in (odir / jid).glob("*.md")) if (odir / jid).exists() else []
    P("cron output files:", files)
    J["cron_output_files"] = files

    # 09:40 root-cause evidence: wrapper versions, runtime pin, py312 presence, collector bootstrap
    w = (HERMES / "scripts/capture_session_0940.py")
    wb = (HERMES / "scripts/capture_session_0940.py.before_v13_2")
    col = ROOT / "backtests/local_ai_20261220/collector/collector.py"
    E = dict(wrapper_has_py312_pin="Python312" in w.read_text(encoding="utf-8") if w.exists() else None,
             before_v13_2_exists=wb.exists(),
             before_v13_2_has_py312_pin=("Python312" in wb.read_text(encoding="utf-8")) if wb.exists() else None,
             py312_present=Path(r"C:/Users/HOME/AppData/Local/Programs/Python/Python312/python.exe").is_file(),
             collector_bootstrap_line=[i + 1 for i, l in enumerate(col.read_text(encoding="utf-8").splitlines()) if "_bootstrap_calendar" in l][:3],
             collector_dir_has_calendar_py=(col.parent / "calendar.py").exists())
    P("09:40 evidence:", E)
    J["capture_0940"] = E

    # LAST30 timeout evidence
    lc = (ROOT / "data/lse_client.py").read_text(encoding="utf-8")
    T = dict(lse_max_retry_wait=re.search(r"MAX_RETRY_WAIT_S\s*=\s*(\d+)", lc).group(1) if "MAX_RETRY_WAIT_S" in lc else None,
             lse_comment_mentions_cron_timeout=("3600s" in lc),
             lse_request_timeout=re.search(r"def _request\([^)]*timeout: int = (\d+)", lc).group(1) if "def _request(" in lc else None,
             lse_retries=re.search(r"def _request\([^)]*retries: int = (\d+)", lc).group(1) if "def _request(" in lc else None,
             script_has_bounded_fetch_timeout=("timeout=75" in (ROOT / "jobs/last30_overnight_paper.py").read_text(encoding="utf-8")),
             script_has_transaction_file=(".transaction" in (ROOT / "jobs/last30_overnight_paper.py").read_text(encoding="utf-8")),
             script_has_ledger_dup_check=("Duplicate ledger key" in (ROOT / "jobs/last30_overnight_paper.py").read_text(encoding="utf-8")),
             scheduled_copy_same=((ROOT / "jobs/last30_overnight_paper.py").read_bytes() == (HERMES / "scripts/last30_overnight_paper.py").read_bytes()))
    led = [json.loads(x) for x in (ROOT / "logs/last30_trades.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    st = read_json(ROOT / "jobs/last30_state.json")
    keys = [(r["symbol"], r["date"], r.get("status")) for r in led]
    T.update(ledger_rows=len(led), ledger_unique_keys=len(set(keys)), ledger_dup_keys=len(keys) - len(set(keys)),
             ledger_statuses=pd.Series([r.get("status") for r in led]).value_counts().to_dict(),
             ledger_max_date=max(r["date"] for r in led), state_pending=len(st.get("pending", [])),
             state_done=len(st.get("done", [])),
             pending_dates=sorted({p["date"] for p in st.get("pending", [])}))
    P("LAST30 evidence:", T)
    J["last30_timeout"] = T

    # ---------- 5. stale vs future timestamps across datasets ----------
    F = {}
    d = pd.read_parquet(ROOT / "data/sp500_daily.parquet", columns=["date"])
    F["sp500_daily_max"] = str(pd.to_datetime(d.date).max().date())
    F["underlying_daily_long_max"] = str(pd.to_datetime(spy.date).max().date())
    panel = pd.read_parquet(ROOT / "data/last30_12names.parquet", columns=["date"])
    F["last30_panel_max"] = str(pd.to_datetime(panel.date).max().date())
    lse = pd.read_parquet(ROOT / "data/lse/SPY_1m.parquet", columns=["time"])
    F["lse_spy_1m_max_et"] = str(lse.time.max().tz_convert("America/New_York"))
    e = pd.read_parquet(ROOT / "data/earnings_sp500.parquet", columns=["datetime"])
    tt = pd.to_datetime(e.datetime, utc=True)
    F["earnings_rows_future_dated"] = int((tt > pd.Timestamp(now_utc, tz="UTC")).sum())
    F["earnings_max"] = str(tt.max())
    P("freshness:", F)
    J["freshness"] = F

    (OUT / "stage3_audit.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    (OUT / "stage3_audit.json").write_text(json.dumps(J, indent=1, default=str))


if __name__ == "__main__":
    main()

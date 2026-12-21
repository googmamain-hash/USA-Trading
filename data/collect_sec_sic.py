#!/usr/bin/env python3
"""Fetch SEC SIC / sector classification for the core US research universe.

Sources (public, free):
  https://www.sec.gov/files/company_tickers.json           (ticker -> CIK)
  https://data.sec.gov/submissions/CIK##########.json      (sic, sicDescription, name, category)

Honors SEC fair-access: descriptive User-Agent, global 0.11 s between requests, 8 threads.
Caches minimal fields per CIK under data/sec_sic/cache/ (resumable).
Output: data/sec_sic/universe_sic.parquet
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

ROOT = Path("C:/USA Trading")
OUT = ROOT / "data/sec_sic"
CACHE = OUT / "cache"
UA = {"User-Agent": "USA Trading Research hermes@example.com", "Accept-Encoding": "gzip, deflate"}
UNIV = ROOT / "backtests/local_ai_dolt_20261220/universe_core_inventory.csv"

# SEC SIC division ranges (Division of Corporation Finance SIC code list)
DIVISIONS = [
    (100, 999, "Agriculture, Forestry & Fishing"),
    (1000, 1499, "Mining"),
    (1500, 1799, "Construction"),
    (2000, 3999, "Manufacturing"),
    (4000, 4999, "Transportation, Communications & Utilities"),
    (5000, 5999, "Wholesale & Retail Trade"),
    (6000, 6999, "Finance, Insurance & Real Estate"),
    (7000, 8999, "Services"),
    (9000, 9999, "Public Administration / Other"),
]


def division(sic) -> str:
    try:
        s = int(sic)
    except Exception:  # noqa: BLE001
        return "Unknown"
    for lo, hi, name in DIVISIONS:
        if lo <= s <= hi:
            return name
    return "Unknown"


_lock = threading.Lock()
_next = [time.time()]


def fetch(url: str, timeout: int = 30) -> dict:
    with _lock:                       # global 0.11 s spacing
        wait = _next[0] - time.time()
        if wait > 0:
            time.sleep(wait)
        _next[0] = time.time() + 0.11
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            import gzip
            raw = gzip.decompress(raw)
    return json.loads(raw)


def norm(t: str) -> str:
    return str(t).upper().strip().replace(".", "-").replace("/", "-")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    uni = pd.read_csv(UNIV)
    syms = sorted(uni.act_symbol.astype(str).unique())
    print("universe", len(syms))

    tk = fetch("https://www.sec.gov/files/company_tickers.json")
    tmap = {}
    for v in tk.values():
        t = str(v["ticker"]).upper()
        tmap.setdefault(t, int(v["cik_str"]))
        tmap.setdefault(t.replace("-", ""), int(v["cik_str"]))
        tmap.setdefault(t.replace("-", "."), int(v["cik_str"]))
    print("SEC tickers", len(tmap))

    cik_of, unmatched = {}, []
    for s in syms:
        c = tmap.get(norm(s)) or tmap.get(norm(s).replace("-", "")) or tmap.get(s.upper())
        if c:
            cik_of[s] = c
        else:
            unmatched.append(s)
    print("matched", len(cik_of), "unmatched", len(unmatched), unmatched[:20])

    def one(cik: int):
        p = CACHE / f"{cik:010d}.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        d = fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        rec = {k: d.get(k) for k in ("cik", "name", "sic", "sicDescription", "entityType",
                                     "category", "fiscalYearEnd", "tickers", "exchanges", "stateOfIncorporation")}
        p.write_text(json.dumps(rec), encoding="utf-8")
        return rec

    ciks = sorted(set(cik_of.values()))
    done, errs = {}, []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(one, c): c for c in ciks}
        for i, f in enumerate(as_completed(futs), 1):
            c = futs[f]
            try:
                done[c] = f.result()
            except Exception as e:  # noqa: BLE001
                errs.append((c, repr(e)[:120]))
            if i % 200 == 0:
                print(f"  {i}/{len(ciks)} ciks ({time.time()-t0:.0f}s) errs={len(errs)}")

    rows = []
    for s in syms:
        c = cik_of.get(s)
        r = done.get(c) if c else None
        rows.append(dict(symbol=s, cik=c, sec_name=(r or {}).get("name"),
                         sic=(r or {}).get("sic"), sic_description=(r or {}).get("sicDescription"),
                         sic_division=division((r or {}).get("sic")),
                         entity_type=(r or {}).get("entityType"), category=(r or {}).get("category"),
                         fiscal_year_end=(r or {}).get("fiscalYearEnd"),
                         sec_tickers=",".join((r or {}).get("tickers") or []) if r else None,
                         sec_exchanges=",".join((r or {}).get("exchanges") or []) if r else None,
                         matched=bool(r)))
    out = pd.DataFrame(rows).merge(uni[["act_symbol", "is_etf"]], left_on="symbol", right_on="act_symbol", how="left").drop(columns=["act_symbol"])
    out.to_parquet(OUT / "universe_sic.parquet", index=False)
    print("wrote", OUT / "universe_sic.parquet", len(out), "matched", int(out.matched.sum()),
          "| etf", int((out.is_etf.fillna(0) == 1).sum()), "| errs", len(errs))
    print("unmatched symbols:", [s for s in syms if s not in cik_of][:40])
    print("division counts:", out.sic_division.value_counts().head(12).to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

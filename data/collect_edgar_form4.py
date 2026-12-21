#!/usr/bin/env python3
"""Pull SEC EDGAR Form 4 filings for the 10 US tickers (2015+) — PARALLEL version (8 workers,
global throttle ≈9 req/s to respect SEC's 10 req/s). Parses insider transactions into
data/edgar/form4_transactions.parquet. Raw XML cached in data/edgar/f4/{accession}.xml
(resumable — already downloaded files are skipped).
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "edgar"
CACHE = OUT / "f4"
UA = {"User-Agent": "USA-Trading-Research research@example.com"}
CIK = {"AAPL": "0000320193", "AMD": "0000002488", "AMZN": "0001018724", "AVGO": "0001730168",
       "GOOGL": "0001652044", "META": "0001326801", "MSFT": "0000789019", "MU": "0000723125",
       "NVDA": "0001045810", "TSLA": "0001318605"}
MIN_INT = 0.11

_lock = threading.Lock()
_last = [0.0]


def _throttle():
    while True:
        with _lock:
            now = time.time()
            wait = _last[0] + MIN_INT - now
            if wait <= 0:
                _last[0] = now
                return
        time.sleep(min(max(wait, 0.001), 0.05))


def get(url: str) -> bytes:
    _throttle()
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5)
    raise RuntimeError(f"fetch failed {url}: {last}")


def list_form4():
    items = []
    for sym, cik in CIK.items():
        d = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
        blks = [d["filings"]["recent"]]
        for f in d["filings"].get("files", []):
            try:
                blks.append(json.loads(get(f"https://data.sec.gov/submissions/{f['name']}")))
            except Exception as e:  # noqa: BLE001
                print("file ERR", f, repr(e)[:100], flush=True)
        for b in blks:
            for fm, dt, acc, doc in zip(b.get("form", []), b.get("filingDate", []),
                                        b.get("accessionNumber", []), b.get("primaryDocument", [])):
                if fm in ("4", "4/A") and dt >= "2015-01-01":
                    items.append((sym, cik, acc, doc.split("/")[-1], dt))
    return items


def fetch_one(it):
    sym, cik, acc, doc, dt = it
    p = CACHE / f"{acc}.xml"
    if not p.exists():
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"
        try:
            p.write_bytes(get(url))
        except Exception as e:  # noqa: BLE001
            return (acc, False, repr(e)[:80])
    return (acc, True, "")


def parse_xml(b: bytes):
    try:
        root = ET.fromstring(b)
    except Exception:  # noqa: BLE001
        return []
    owner = root.findtext(".//{*}rptOwnerName") or ""
    off = (root.findtext(".//{*}isOfficer") or "").lower() == "true"
    dirr = (root.findtext(".//{*}isDirector") or "").lower() == "true"
    rows = []
    for path in (".//{*}nonDerivativeTransaction", ".//{*}derivativeTransaction"):
        for t in root.findall(path):
            code = (t.findtext(".//{*}transactionCode") or "").strip()
            if not code:
                continue
            rows.append({"owner": owner, "officer": off, "director": dirr,
                         "txn_date": t.findtext(".//{*}transactionDate/{*}value"),
                         "code": code,
                         "shares": t.findtext(".//{*}transactionShares/{*}value"),
                         "price": t.findtext(".//{*}transactionPricePerShare/{*}value"),
                         "post_shares": t.findtext(".//{*}sharesOwnedFollowingTransaction/{*}value")})
    return rows


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    items = list_form4()
    print("form4 filings to fetch", len(items), "cached", sum((CACHE / f"{a}.xml").exists() for _, _, a, _, _ in items), flush=True)
    todo = [it for it in items if not (CACHE / f"{it[2]}.xml").exists()]
    fails = 0
    done = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(fetch_one, it) for it in todo]
        for f in as_completed(futs):
            acc, ok, err = f.result()
            done += 1
            if not ok:
                fails += 1
                if fails <= 10:
                    print("xml ERR", acc, err, flush=True)
            if done % 500 == 0:
                print("progress", done, "/", len(todo), "fails", fails, flush=True)
    allrows = []
    for sym, cik, acc, doc, dt in items:
        p = CACHE / f"{acc}.xml"
        if not p.exists():
            continue
        for r in parse_xml(p.read_bytes()):
            r.update({"symbol": sym, "filing_date": dt, "accession": acc})
            allrows.append(r)
    df = pd.DataFrame(allrows)
    df.to_parquet(OUT / "form4_transactions.parquet", index=False)
    print("rows", len(df), "->", OUT / "form4_transactions.parquet")
    print(df.code.value_counts().head(12).to_dict())


if __name__ == "__main__":
    main()

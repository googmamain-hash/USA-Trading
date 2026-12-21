#!/usr/bin/env python3
"""London Strategic Edge (LSE) data client. Key lives in .env as LSE_KEY.
Docs: https://www.londonstrategicedge.com/docs/data-export
Free plan: 120 months history, 2.5M rows/export, 12.5M rows/day, 1 download at a time.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://download.londonstrategicedge.com"
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def api_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.strip().startswith("LSE_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("LSE_KEY not in .env")


def _request(path: str, params: dict | None = None, timeout: int = 900, retries: int = 6):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"X-API-Key": api_key()})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="ignore")[:400]
            if e.code in (429, 503) and attempt < retries - 1:
                ra = e.headers.get("Retry-After")
                wait = int(ra) if ra and ra.isdigit() else 5 * (attempt + 1)
                print(f"  http {e.code}: {body[:120]} — wait {wait}s")
                time.sleep(wait)
                continue
            raise


def usage() -> dict:
    return json.loads(_request("/v3/usage")[0].decode())


def pairs(market: str, q: str = "", limit: int = 5) -> dict:
    return json.loads(_request("/v3/pairs", {"market": market, "q": q, "limit": limit})[0].decode())


def export(market: str, symbol: str, timeframe: str, dfrom: str, dto: str,
           fmt: str = "parquet", **extra) -> tuple[bytes, dict]:
    params = {"market": market, "symbol": symbol, "timeframe": timeframe,
              "from": dfrom, "to": dto, "format": fmt, "adjusted": 1}
    params.update(extra)
    return _request("/v3/export", params, timeout=1800)


def export_to_file(market: str, symbol: str, timeframe: str, dfrom: str, dto: str,
                   out_path: Path, fmt: str = "parquet", **extra) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    body, hdrs = export(market, symbol, timeframe, dfrom, dto, fmt=fmt, **extra)
    out_path.write_bytes(body)
    chk = hdrs.get("x-checksum-sha256") or hdrs.get("X-Checksum-Sha256")
    import hashlib
    ok = (hashlib.sha256(body).hexdigest() == chk) if chk else None
    print(f"{symbol} {timeframe} {dfrom}->{dto}: {len(body)/1e6:.2f}MB rows={hdrs.get('x-export-rows')} "
          f"file_rows={hdrs.get('x-export-file-rows')} sha_ok={ok} -> {out_path}")
    return out_path

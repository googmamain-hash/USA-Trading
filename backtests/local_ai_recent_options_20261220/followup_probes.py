"""Follow-up inventory probes: (a) option daily history depth on the same OSI,
(f) full /v3/options/chain SPX row-key check. Appends to inventory.json."""
from __future__ import annotations

import io
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, "C:/USA Trading/data")
from lse_client import _request  # noqa: E402

LAST = {"t": 0.0}


def req(path, params=None, timeout=900):
    gap = 1.1 - (time.time() - LAST["t"])
    if gap > 0:
        time.sleep(gap)
    LAST["t"] = time.time()
    try:
        body, h = _request(path, params, timeout=timeout)
        return 200, body, h, ""
    except Exception as e:
        code = getattr(e, "code", None)
        try:
            msg = e.read().decode(errors="ignore")[:300]
        except Exception:
            msg = str(e)[:300]
        return code, None, {}, msg


inv = json.loads((HERE / "inventory.json").read_text(encoding="utf-8"))

# (a) follow-up: 1y window, same OSI
p = {"market": "us_options", "symbol": "AAPL  260622C00292500", "data": "candles",
     "timeframe": "1d", "from": "2025-06-22", "to": "2026-06-22"}
code, body, h, err = req("/v3/export", p)
ans = {"path": "/v3/export", "params": dict(p), "http": code,
       "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
       "error": err or None, "x_export_rows": h.get("x-export-rows"),
       "x_lse3_adjusted": h.get("x-lse3-adjusted")}
if code == 200:
    d = pd.read_parquet(io.BytesIO(body))
    ans.update({"rows": int(len(d)), "columns": [str(c) for c in d.columns],
                "time_range": [str(d.time.min()), str(d.time.max())],
                "rows_volume_nonzero": int((d.volume > 0).sum()),
                "rows_trades_nonzero": int((d.trades > 0).sum())})
inv["probes"]["a_followup_1y_window"] = {"request": {"path": "/v3/export", "params": dict(p)},
                                         "answer": ans}

# (f) follow-up: full row keys of chain
p2 = {"underlying": "SPX"}
code2, body2, h2, err2 = req("/v3/options/chain", p2)
ans2 = {"path": "/v3/options/chain", "params": dict(p2), "http": code2,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "error": err2 or None}
if code2 == 200:
    r = json.loads(body2.decode())
    rows = r.get("rows", [])
    keys = sorted({k for row in rows for k in row})
    settle = [k for k in keys if any(t in k.lower() for t in
             ("settle", "settlement", "exercise_style", "am", "pm"))]
    ans2.update({"top_keys": sorted(r.keys()), "returned": r.get("returned"),
                 "contracts": r.get("contracts"), "row_keys": keys,
                 "settlement_like_keys": settle,
                 "note": "'am'/'pm' substring matches inside other words count too; "
                         "no dedicated settle/AM/PM field expected"})
inv["probes"]["f_followup_chain_keys"] = {"request": {"path": "/v3/options/chain", "params": dict(p2)},
                                          "answer": ans2}

inv["followup_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
(HERE / "inventory.json").write_text(json.dumps(inv, indent=1, default=str),
                                     encoding="utf-8")
print(json.dumps({"a": {k: ans.get(k) for k in ("http", "rows", "columns", "time_range",
                                                "rows_volume_nonzero", "rows_trades_nonzero",
                                                "x_export_rows", "x_lse3_adjusted")},
                  "f": {k: ans2.get(k) for k in ("http", "row_keys", "settlement_like_keys",
                                                 "returned", "contracts")}},
                 indent=1))

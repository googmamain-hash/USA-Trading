"""(a) depth probe: daily option OHLC on an old phase3-era OSI (full-life window)."""
import io
import json
import sys
import time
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
        try:
            msg = e.read().decode(errors="ignore")[:200]
        except Exception:
            msg = str(e)[:200]
        return getattr(e, "code", None), None, {}, msg


p = {"market": "us_options", "symbol": "AAPL  240405C00170000", "data": "candles",
     "timeframe": "1d", "from": "2024-03-06", "to": "2024-04-05"}
code, body, h, err = req("/v3/export", p)
out = {"path": "/v3/export", "params": dict(p), "http": code, "error": err or None,
       "x_export_rows": h.get("x-export-rows"),
       "x_lse3_adjusted": h.get("x-lse3-adjusted")}
if code == 200:
    df = pd.read_parquet(io.BytesIO(body))
    out.update({"rows": int(len(df)), "columns": [str(c) for c in df.columns],
                "time_range": [str(df.time.min()), str(df.time.max())],
                "rows_volume_nonzero": int((df.volume > 0).sum()),
                "rows_trades_nonzero": int((df.trades > 0).sum()),
                "sample2": json.dumps(df.head(2).to_dict("records"), default=str)[:500]})
inv_path = HERE / "inventory.json"
inv = json.loads(inv_path.read_text(encoding="utf-8"))
inv["probes"]["a_followup_old_osi_2024"] = {
    "request": {"path": "/v3/export", "params": dict(p)}, "answer": out}
inv_path.write_text(json.dumps(inv, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1))

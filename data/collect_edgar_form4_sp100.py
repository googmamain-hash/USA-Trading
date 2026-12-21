#!/usr/bin/env python3
"""Runner: EDGAR Form 4 collector for the S&P 100 universe (shares the f4 cache/parser)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import collect_edgar_form4 as c  # noqa: E402

c.CIK = json.loads((HERE / "edgar" / "sp100_universe.json").read_text())
c.OUT = c.OUT / "sp100"
c.OUT.mkdir(parents=True, exist_ok=True)
c.main()

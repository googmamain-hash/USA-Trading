"""Final verification: identity/bracket decisions, file inventory, quota, notes."""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, "C:/USA Trading/data")
from lse_client import usage  # noqa: E402

raw = HERE / "raw"
stems = sorted(p.name for p in raw.iterdir() if p.is_dir())
conflicts, brackets_ok, no_bracket = [], 0, []
for s in stems:
    pv = json.loads((raw / s / "provenance.json").read_text(encoding="utf-8"))
    if pv.get("identity_decision", {}).get("conflict"):
        conflicts.append(s)
    sel = pv.get("selection") or {}
    if sel.get("selected_strike") is not None:
        brackets_ok += 1
    if (pv.get("rejection") or {}).get("reason_code") == "NO_BRACKET":
        no_bracket.append(s)

# pilot.csv == recent.csv ?
import hashlib
h1 = hashlib.sha256((HERE / "pilot.csv").read_bytes()).hexdigest()
h2 = hashlib.sha256(Path(r"C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\pilot_review\recent.csv").read_bytes()).hexdigest()
h3 = hashlib.sha256((HERE / "pilot_check.py").read_bytes()).hexdigest()
h4 = hashlib.sha256(Path(r"C:\USA Trading\backtests\local_ai_phase3_20261220\pilot_check.py").read_bytes()).hexdigest()

u = usage()
files = sorted(str(p.relative_to(HERE)) for p in HERE.rglob("*") if p.is_file())
print(json.dumps({
    "stems": len(stems),
    "identity_conflicts": conflicts,
    "selected_strike_present": brackets_ok,
    "no_bracket_rejections": no_bracket,
    "pilot_csv_sha_match_recent": h1 == h2,
    "pilot_check_sha_match_phase3": h3 == h4,
    "usage": {"rows": u["rows"], "weekly": u["weekly"],
              "calls_per_minute": u["calls_per_minute"], "rate_mbit": u["rate_mbit"]},
    "file_count": len(files),
    "top_level_files": [f for f in files if "/" not in f],
    "raw_stem_dirs": sum(1 for f in files if f.startswith("raw/") and f.endswith("provenance.json")),
}, indent=1))

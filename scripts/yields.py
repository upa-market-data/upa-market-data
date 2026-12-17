"""Treasury yield history for the Treasury Yields section (used by fetch_data.py).

Writes yields.json: one shared list of dates and, for each maturity, its yields
on those dates (null where a day is missing). The last ~400 days are daily;
older history is weekly to keep the file small. Source: U.S. Treasury via FRED.
"""
import json, sys
from sources import fred

TENORS = [("DGS1MO", "1M"), ("DGS3MO", "3M"), ("DGS6MO", "6M"), ("DGS1", "1Y"), ("DGS2", "2Y"),
          ("DGS3", "3Y"), ("DGS5", "5Y"), ("DGS7", "7Y"), ("DGS10", "10Y"), ("DGS20", "20Y"),
          ("DGS30", "30Y")]
YEARS = 10
DAILY_DAYS = 400


def build_yields(path="yields.json"):
    series = {}
    for sid, label in TENORS:
        try:
            series[label] = dict(fred(sid, "lin", YEARS * 366 + 40))
        except Exception as e:
            print(f"Yields {sid} failed: {e}", file=sys.stderr)
    if len(series) < 6:
        print("Yields: too few maturities, keeping the previous file", file=sys.stderr)
        return False
    dates = sorted(set().union(*[s.keys() for s in series.values()]))
    cut = dates[-DAILY_DAYS * 5 // 7] if len(dates) > DAILY_DAYS else dates[0]
    keep = [d for i, d in enumerate(dates) if d >= cut or i % 5 == 0 or i == len(dates) - 1]
    out = {"source": "U.S. Department of the Treasury via FRED", "dates": keep,
           "tenors": [lab for _, lab in TENORS if lab in series],
           "values": {lab: [series[lab].get(d) for d in keep] for _, lab in TENORS if lab in series}}
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"wrote {path}: {len(keep)} dates, {len(out['tenors'])} maturities")
    return True

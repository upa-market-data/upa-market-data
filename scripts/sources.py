#!/usr/bin/env python3
"""Settings and data sources for the UPA market data feed (used by fetch_data.py).

Pulls interest rates and local economic data from FRED, housing data from
Zillow Research, and real estate headlines from Connect CRE, then writes
data.json. Runs on GitHub Actions; needs the FRED_API_KEY secret.
Standard library only.
"""
import csv, io, json, os, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

FRED_KEY = os.environ.get("FRED_API_KEY", "")
UA = {"User-Agent": "UrbanPropertyAdvisors-MarketData/1.0 (vince@urbanpropertyadvisors.com)"}
OUT = os.environ.get("OUT_FILE", "data.json")

# id, label, group, units, source credit
FRED_SERIES = [
    ("DGS10", "10-Year Treasury", "rates", "%", "U.S. Treasury via FRED"),
    ("DGS5", "5-Year Treasury", "rates", "%", "U.S. Treasury via FRED"),
    ("SOFR", "SOFR", "rates", "%", "Federal Reserve Bank of New York via FRED"),
    ("DPRIME", "Prime Rate", "rates", "%", "Federal Reserve via FRED"),
    ("DFEDTARU", "Fed Funds Target (upper)", "rates", "%", "Federal Reserve via FRED"),
    ("MORTGAGE30US", "30-Year Fixed Mortgage", "rates", "%", "Freddie Mac via FRED"),
    ("CPIAUCSL", "Inflation (CPI, year over year)", "economy", "%", "U.S. Bureau of Labor Statistics via FRED"),
    ("CUURS49ASA0", "Inflation, LA & Orange Counties (CPI, year over year)", "economy", "%", "U.S. Bureau of Labor Statistics"),
    ("CALOSA7URN", "Unemployment, Los Angeles County", "economy", "%", "U.S. Bureau of Labor Statistics via FRED"),
    ("CAORAN7URN", "Unemployment, Orange County", "economy", "%", "U.S. Bureau of Labor Statistics via FRED"),
    ("CASAND5URN", "Unemployment, San Diego County", "economy", "%", "U.S. Bureau of Labor Statistics via FRED"),
    ("CAVENT2URN", "Unemployment, Ventura County", "economy", "%", "U.S. Bureau of Labor Statistics via FRED"),
    ("SOFR30DAYAVG", "30-Day Average SOFR (variable-rate index)", "rates", "%", "Federal Reserve Bank of New York via FRED"),
    ("T10Y2Y", "Yield Curve (10-yr minus 2-yr)", "rates", "%", "Federal Reserve Bank of St. Louis via FRED"),
    ("T10YIE", "Inflation Expectations (10-yr)", "rates", "%", "Federal Reserve Bank of St. Louis via FRED"),
    ("DRCRELEXFACBS", "CRE Loan Delinquency Rate", "credit", "%", "Federal Reserve via FRED"),
    ("SUBLPDRCSN", "Banks Tightening CRE Loans", "credit", "net%", "Federal Reserve, Senior Loan Officer Survey, via FRED"),
    ("SUBLPDRCSM", "Banks Tightening Multifamily Loans", "credit", "net%", "Federal Reserve, Senior Loan Officer Survey, via FRED"),
    ("BOGZ1FL075035503Q", "Commercial Property Prices (U.S.)", "credit", "%", "Federal Reserve, Financial Accounts, via FRED"),
    ("SMS06310840000000001", "Jobs, Los Angeles County", "local", "kjobs", "U.S. Bureau of Labor Statistics via FRED"),
    ("SMS06112440000000001", "Jobs, Orange County", "local", "kjobs", "U.S. Bureau of Labor Statistics via FRED"),
    ("OXNA106NA", "Jobs, Ventura County", "local", "kjobs", "U.S. Bureau of Labor Statistics via FRED"),
    ("LOSA106BPPRIVSA", "Housing Permits, LA & Orange Counties", "local", "units", "U.S. Census Bureau via FRED"),
]
FRED_UNITS = {"CPIAUCSL": "pc1", "BOGZ1FL075035503Q": "pc1"}  # percent change from a year ago
# Quarterly and monthly local series need a longer look-back for their charts.
FRED_DAYS = {"DRCRELEXFACBS": 2000, "SUBLPDRCSN": 2000, "SUBLPDRCSM": 2000, "BOGZ1FL075035503Q": 2000,
             "SMS06310840000000001": 1100, "SMS06112440000000001": 1100, "OXNA106NA": 1100,
             "LOSA106BPPRIVSA": 1100,
             "CALOSA7URN": 800, "CAORAN7URN": 800, "CASAND5URN": 800, "CAVENT2URN": 800}

ZILLOW = [
    ("zhvi", "Typical home value",
     "https://files.zillowstatic.com/research/public_csvs/zhvi/County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv"),
    ("zori", "Typical rent",
     "https://files.zillowstatic.com/research/public_csvs/zori/County_zori_uc_sfrcondomfr_sm_month.csv"),
]
AREAS = ["Los Angeles County", "Orange County", "San Diego County", "Ventura County"]  # California counties

NEWS = [
    ("la", "Los Angeles", "https://www.connectcre.com/feed?story-market=los-angeles"),
    ("ca", "California", "https://www.connectcre.com/feed?story-market=california"),
    ("finance", "Capital markets", "https://www.connectcre.com/feed?property-sector=finance"),
]


def get(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fred(series_id, units="lin", days=400):
    start = (date.today() - timedelta(days=days)).isoformat()
    q = urllib.parse.urlencode({
        "series_id": series_id, "api_key": FRED_KEY, "file_type": "json",
        "observation_start": start, "units": units})
    data = json.loads(get("https://api.stlouisfed.org/fred/series/observations?" + q))
    pts = [(o["date"], float(o["value"])) for o in data["observations"] if o["value"] not in (".", "")]
    if not pts:
        raise ValueError("no observations")
    return pts


BLS_IDS = {"CUURS49ASA0"}  # not on FRED; read straight from the BLS public API (no key needed)


def bls_yoy(series_id):
    """Year-over-year % change for a monthly BLS series, as (date, value) points."""
    data = json.loads(get("https://api.bls.gov/publicAPI/v1/timeseries/data/" + series_id))
    rows = data["Results"]["series"][0]["data"]
    lvl = {}
    for r in rows:
        if r["period"].startswith("M") and r["period"] != "M13" and r["value"] not in ("-", ""):
            lvl[(int(r["year"]), int(r["period"][1:]))] = float(r["value"])
    pts = []
    for (y, m), v in sorted(lvl.items()):
        prev = lvl.get((y - 1, m))
        if prev:
            pts.append((f"{y}-{m:02d}-01", (v / prev - 1) * 100))
    if not pts:
        raise ValueError("no observations")
    return pts


def thin(points, keep=60):
    """Keep about `keep` points for the chart, always including the last."""
    if len(points) <= keep:
        return points
    step = len(points) / keep
    out = [points[int(i * step)] for i in range(keep)]
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out


def change_vs(points, days):
    last_d = datetime.fromisoformat(points[-1][0]).date()
    target = last_d - timedelta(days=days)
    older = [p for p in points if datetime.fromisoformat(p[0]).date() <= target]
    return round(points[-1][1] - older[-1][1], 2) if older else None


def pct_vs(points, days):
    last_d = datetime.fromisoformat(points[-1][0]).date()
    older = [p for p in points if datetime.fromisoformat(p[0]).date() <= last_d - timedelta(days=days)]
    return round((points[-1][1] / older[-1][1] - 1) * 100, 1) if older and older[-1][1] else None


def build_fred():
    out = []
    for sid, label, group, unit, src in FRED_SERIES:
        try:
            pts = bls_yoy(sid) if sid in BLS_IDS else fred(sid, FRED_UNITS.get(sid, "lin"), FRED_DAYS.get(sid, 400))
            out.append({
                "id": sid, "label": label, "group": group, "unit": unit, "source": src,
                "value": round(pts[-1][1], 2), "date": pts[-1][0],
                "chg_1m": change_vs(pts, 30), "chg_1y": change_vs(pts, 365), "chg_1y_pct": pct_vs(pts, 365),
                "history": [[d, round(v, 3)] for d, v in thin(pts)],
                "url": ("https://data.bls.gov/timeseries/" if sid in BLS_IDS else "https://fred.stlouisfed.org/series/") + sid,
            })
        except Exception as e:  # keep going; one bad series shouldn't break the page
            print(f"FRED {sid} failed: {e}", file=sys.stderr)
    return out


def build_zillow():
    out = []
    for key, label, url in ZILLOW:
        try:
            rows = list(csv.reader(io.StringIO(get(url, 120).decode("utf-8"))))
            head = rows[0]
            date_cols = [i for i, h in enumerate(head) if h[:2] in ("19", "20")]
            name_i = head.index("RegionName")
            st_i = next((head.index(c) for c in ("State", "StateName") if c in head), None)
            for nice in AREAS:
                row = next((r for r in rows[1:] if r[name_i] == nice and
                            (st_i is None or r[st_i] in ("CA", "California"))), None)
                if not row:
                    print(f"Zillow {key}: {nice} not found", file=sys.stderr)
                    continue
                pts = [(head[i], float(row[i])) for i in date_cols if row[i]]
                pts = pts[-25:]
                last, yago = pts[-1][1], (pts[-13][1] if len(pts) >= 13 else None)
                out.append({
                    "id": f"{key}-{nice}", "metric": key, "label": label, "area": nice.replace(" County", ""),
                    "value": round(last), "date": pts[-1][0],
                    "chg_1y_pct": round((last / yago - 1) * 100, 1) if yago else None,
                    "history": [[d, round(v)] for d, v in pts],
                    "source": "Zillow", "url": "https://www.zillow.com/research/data/",
                })
        except Exception as e:
            print(f"Zillow {key} failed: {e}", file=sys.stderr)
    return out

#!/usr/bin/env python3
"""Daily market data feed for urbanpropertyadvisors.com.

Writes data.json from FRED, Zillow Research and Connect CRE (see sources.py),
plus estate & gift tax feeds for the Estate & Gift page (see estate.py).
Runs on GitHub Actions; needs the FRED_API_KEY secret. Standard library only.
"""
import json, os, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from sources import FRED_KEY, OUT, NEWS, get, build_fred, build_zillow
from estate import build_estate


def build_news(limit=6):
    out = {}
    for key, label, url in NEWS:
        try:
            root = ET.fromstring(get(url))
            items = []
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                link = (it.findtext("link") or "").strip()
                pub = it.findtext("pubDate")
                try:
                    d = parsedate_to_datetime(pub).date().isoformat() if pub else None
                except Exception:
                    d = None
                if title and link.startswith("https://"):
                    items.append({"title": title, "link": link, "date": d})
                if len(items) >= limit:
                    break
            out[key] = {"label": label, "items": items}
        except Exception as e:
            print(f"News {key} failed: {e}", file=sys.stderr)
    return out


INDEX_NAMES = {"DGS5": "5-yr Treasury", "DGS10": "10-yr Treasury", "SOFR": "SOFR", "DPRIME": "Prime"}


def build_commercial(series, path="spreads.json"):
    """Indicative commercial loan rates = today's index + the spreads in spreads.json."""
    try:
        cfg = json.load(open(path))
    except Exception as e:
        print(f"spreads.json not read: {e}", file=sys.stderr)
        return None
    latest = {s["id"]: s for s in series}
    rows = []
    for ln in cfg.get("loans", []):
        idx = latest.get(ln.get("index"))
        if not idx:
            continue
        lo, hi = float(ln["low"]), float(ln["high"])
        rows.append({
            "label": ln["label"], "term": ln.get("term", ""),
            "index": INDEX_NAMES.get(ln["index"], ln["index"]), "index_value": idx["value"], "index_date": idx["date"],
            "spread_low": int(lo), "spread_high": int(hi),
            "rate_low": round(idx["value"] + lo / 100, 2), "rate_high": round(idx["value"] + hi / 100, 2),
        })
    return {"reviewed": cfg.get("reviewed"), "loans": rows} if rows else None


def main():
    if not FRED_KEY:
        sys.exit("FRED_API_KEY is not set")
    prev = {}
    if os.path.exists(OUT):
        try:
            prev = json.load(open(OUT))
        except Exception:
            prev = {}
    data = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "series": build_fred(),
        "housing": build_zillow(),
        "news": build_news(),
        "estate": build_estate(prev.get("estate")),
    }
    data["commercial"] = build_commercial(data["series"] or prev.get("series", []))
    # If a source fails today, keep yesterday's numbers instead of a blank card.
    for k in ("series", "housing", "news", "commercial", "estate"):
        if not data[k] and prev.get(k):
            data[k] = prev[k]
    with open(OUT, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"wrote {OUT}: {len(data['series'])} series, {len(data['housing'])} housing, "
          f"{sum(len(v['items']) for v in data['news'].values())} headlines")
    try:
        from yields import build_yields
        build_yields()
    except Exception as e:  # yield history is extra; never block data.json
        print(f"Yields failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()

# Urban Property Advisors: daily market data

This repository runs `scripts/fetch_data.py` on a schedule (weekdays, about 6:20 am and 3:20 pm Pacific).
It saves `data.json`, which the Market Data page on urbanpropertyadvisors.com reads.

Sources: FRED (Federal Reserve Bank of St. Louis), Zillow Research, Connect CRE (headlines).

Commercial loan rates: edit spreads.json (pencil icon on GitHub) to change the spread ranges.
The page shows each day's Treasury or SOFR rate plus these spreads.

Setup
1. Add a repository secret named `FRED_API_KEY` (Settings > Secrets and variables > Actions).
2. Go to Actions > Update market data > Run workflow to create the first `data.json`.

To add or remove a series, edit the FRED_SERIES list at the top of scripts/fetch_data.py.

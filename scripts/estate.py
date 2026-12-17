"""Estate & gift tax feeds for the Estate & Gift page (used by fetch_data.py).

guidance: IRS documents from the Federal Register API that mention
estate, gift or generation-skipping tax (paperwork comment requests are skipped).
news: estate and gift tax headlines from Google News.
"""
import json, re, sys, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from sources import get

FR_TERMS = '"estate tax" | "gift tax" | "generation-skipping" | "estate and gift" | "Form 706" | "Form 709"'
FR_SKIP = re.compile(r"comment request|requesting comments|collection activities|information collection|paperwork reduction|submission for omb", re.I)
FR_TOPIC = re.compile(r"estate|gift|trust|generation|decedent|inherit|valuation|apprais|art advisory|charitable|2032|2056|706|709|basis", re.I)
FR_KIND = {"Rule": "Final rule", "Proposed Rule": "Proposed rule", "Notice": "Notice"}
NEWS_Q = '"estate tax" OR "gift tax" OR "estate planning" OR "generation-skipping" OR "Form 706" when:30d'
NEWS_DROP = re.compile(r"real estate tax|property tax|tax rate|\b\d{1,2}(:\d\d)?\s?[ap]\.?m\b|\bCLE\b|webinar|seminar|podcast|workshop|register now|sponsored", re.I)
NEWS_KEEP = re.compile(r"estate|gift tax|trust|inherit|heir|706|709|exemption|step-up|basis|irs", re.I)


def federal_register(limit=6):
    q = [("per_page", "40"), ("order", "newest"), ("conditions[term]", FR_TERMS),
         ("conditions[agencies][]", "internal-revenue-service")]
    for f in ("title", "html_url", "publication_date", "type"):
        q.append(("fields[]", f))
    data = json.loads(get("https://www.federalregister.gov/api/v1/documents.json?" + urllib.parse.urlencode(q)))
    items, seen = [], set()
    for r in data.get("results", []):
        t = (r.get("title") or "").strip()
        key = t.lower()[:70]
        if not t or key in seen or FR_SKIP.search(t) or not FR_TOPIC.search(t) or not (r.get("html_url") or "").startswith("https://"):
            continue
        seen.add(key)
        items.append({"title": t, "link": r["html_url"], "date": r.get("publication_date"),
                      "kind": FR_KIND.get(r.get("type"), r.get("type"))})
        if len(items) >= limit:
            break
    return items


def google_news(limit=7):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": NEWS_Q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    root = ET.fromstring(get(url))
    items, seen = [], set()
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src = (it.findtext("source") or "").strip()
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3].strip()
        key = title.lower()[:60]
        if not title or key in seen or not link.startswith("https://") or not NEWS_KEEP.search(title) or NEWS_DROP.search(title):
            continue
        seen.add(key)
        try:
            d = parsedate_to_datetime(it.findtext("pubDate")).date().isoformat()
        except Exception:
            d = None
        items.append({"title": title, "link": link, "date": d, "source": src})
    items.sort(key=lambda x: x["date"] or "", reverse=True)
    return items[:limit]


def build_estate(prev=None):
    """Build both feeds. If one fails today (e.g. a rate limit), keep yesterday's copy of it."""
    prev = prev or {}
    out = {}
    for key, label, credit, fn in (
        ("guidance", "IRS rules and notices", "Via the Federal Register", federal_register),
        ("news", "Estate & gift tax news", "Via Google News", google_news),
    ):
        try:
            items = fn()
            if items:
                out[key] = {"label": label, "credit": credit, "items": items}
        except Exception as e:
            print(f"Estate feed {key} failed: {e}", file=sys.stderr)
        if key not in out and prev.get(key):
            out[key] = prev[key]
    return out

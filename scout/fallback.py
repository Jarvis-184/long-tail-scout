"""Keyless market-data fallback.

Used only when CoinGecko cannot serve the market panels (no key, key rejected,
or rate-limited). Two sources, both without a key:
  - CoinPaprika: market-cap ranking for the Top 10 panel.
  - GeckoTerminal: Solana pool list, for the gainers/losers panels.
Every number is what the source published; nothing is estimated here.
"""
import requests

PAPRIKA = "https://api.coinpaprika.com/v1/tickers"
GT_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/pools"


def _session(gt=False):
    s = requests.Session()
    s.headers["Accept"] = "application/json;version=20230302" if gt else "application/json"
    return s


def paprika_markets(limit=25, session=None):
    """Top coins by market cap, shaped like CoinGecko market rows."""
    s = session or _session()
    r = s.get(PAPRIKA, params={"limit": max(limit, 25)}, timeout=20)
    r.raise_for_status()
    out = []
    for t in r.json():
        q = (t.get("quotes") or {}).get("USD") or {}
        if q.get("price") is None or q.get("percent_change_24h") is None:
            continue
        out.append({
            "id": t.get("id"),
            "symbol": t.get("symbol"),
            "name": t.get("name"),
            "image": None,
            "current_price": q.get("price"),
            "market_cap": q.get("market_cap"),
            "total_volume": q.get("volume_24h"),
            "price_change_percentage_24h": q.get("percent_change_24h"),
            "sparkline_in_7d": {"price": []},
        })
    out.sort(key=lambda c: -(c.get("market_cap") or 0))
    return out


def gt_solana_markets(pages=2, session=None):
    """Solana tokens by 24h volume from GeckoTerminal, shaped like CoinGecko rows."""
    s = session or _session(gt=True)
    rows = []
    for page in range(1, pages + 1):
        r = s.get(GT_POOLS, params={"page": page, "sort": "h24_volume_usd_desc"}, timeout=20)
        r.raise_for_status()
        for p in r.json().get("data") or []:
            a = p.get("attributes") or {}
            chg = (a.get("price_change_percentage") or {}).get("h24")
            if chg is None:
                continue
            pair = a.get("name") or ""
            sym = pair.split("/")[0].strip()
            if not sym:
                continue
            rows.append({
                "id": sym,
                "symbol": sym,
                "name": pair,
                "image": None,
                "current_price": float(a.get("base_token_price_usd") or 0) or None,
                "market_cap": float(a.get("market_cap_usd") or 0) or None,
                "total_volume": float((a.get("volume_usd") or {}).get("h24") or 0),
                "price_change_percentage_24h": float(chg),
                "sparkline_in_7d": {"price": []},
            })
    best = {}
    for row in rows:
        key = row["symbol"]
        if key not in best or (row["total_volume"] or 0) > (best[key]["total_volume"] or 0):
            best[key] = row
    return list(best.values())

"""Long Tail Scout - one scan run: pools, risk grades, movers, brief, site data."""
import argparse
import datetime as dt
import json
import os

import requests

from . import brief, config, live, movers, render, risk, solana_rpc
from . import fallback
from .coingecko import CoinGecko

SCAN_PAGES = 10          # 10 x 20 = 200 newest pools scanned per run
MAX_CANDIDATES = 8       # deep-checked pools per run
TRENDING_MIN_LIQ = 25_000   # floor for the Trending 24h list (not a safety pass)
TRENDING_COUNT = 3          # trending pools shown
MOVER_THRESHOLD = 15.0   # |1h| % for the why-did-it-move panel


def _age_hours(iso):
    created = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (dt.datetime.now(dt.timezone.utc) - created).total_seconds() / 3600


def scan_pools(cg):
    """Scan newest Solana pools, prefilter, deep-check candidates."""
    scanned = 0
    pref = []
    for page in range(1, SCAN_PAGES + 1):
        resp = cg.megafilter_pools(networks="solana", sort="pool_created_at_desc",
                                   page=page, include="base_token")
        data = resp.get("data") or []
        if not data:
            break
        scanned += len(data)
        tokens = {t["id"]: t for t in resp.get("included", []) if t["type"] == "token"}
        for p in data:
            a = p["attributes"]
            age = _age_hours(a["pool_created_at"])
            if age > config.MAX_POOL_AGE_HOURS:
                continue
            liq = float(a.get("reserve_in_usd") or 0)
            vol = float((a.get("volume_usd") or {}).get("h24") or 0)
            if liq < config.MIN_LIQUIDITY_USD or vol < config.MIN_VOLUME_USD:
                continue
            tid = p["relationships"]["base_token"]["data"]["id"]
            pref.append((p, tokens.get(tid, {}).get("attributes", {}).get("address")))
        if len(pref) >= MAX_CANDIDATES:
            break

    passed = []
    for p, token_addr in pref[:MAX_CANDIDATES]:
        if not token_addr:
            continue
        a = p["attributes"]
        try:
            info = cg.token_info(token_addr).get("data", {}).get("attributes", {})
        except Exception:
            info = {}
        top10 = None
        try:
            th = cg.top_holders(token_addr, holders=10)["data"]["attributes"]["holders"]
            if th:
                top10 = sum(float(h["percentage"]) for h in th)
        except Exception:
            pass
        if top10 is None:
            dist = (info.get("holders") or {}).get("distribution_percentage")
            if dist:
                top10 = float(dist.get("top_10", 0) or 0) or None
        if top10 is None:
            # fresh tokens are not indexed yet; read the largest accounts on-chain
            top10 = solana_rpc.top10_pct_from_chain(token_addr)
        ev = risk.evaluate_pool(a, info, top10)
        if ev["blocked"]:
            continue
        pool_addr = p["address"] if "address" in p else p.get("id", "").split("_")[-1]
        pair = a.get("name", "?")
        symbol = pair.split(" / ")[0]
        chg24 = (a.get("price_change_percentage") or {}).get("h24")
        tx = (a.get("transactions") or {}).get("h24") or {}
        age = _age_hours(a["pool_created_at"])
        vol_wow = None
        try:
            ohlcv = cg._get(f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/day",
                            aggregate=1, limit=8, currency="usd")
            attrs = ohlcv.get("data", {}).get("attributes", {})
            candles = attrs.get("ohlcv_list", [])
            if len(candles) >= 2:
                this_w = sum(c[4] for c in candles[-4:])   # last 4 days volume
                prev_w = sum(c[4] for c in candles[-8:-4]) # prior 4 days
                if prev_w > 0:
                    vol_wow = (this_w - prev_w) / prev_w * 100
        except Exception:
            pass
        verdict = risk.verdict_for_grade(ev["grade"])
        passed.append({
            "pair": pair.replace(" / ", "/"),
            "token_symbol": symbol,
            "token_address": token_addr,
            "pool_address": pool_addr,
            "age_hours": round(age, 1),
            "pool_age_days": round(age / 24),
            "holders": (info.get("holders") or {}).get("count"),
            "top10_holders_pct": round(top10, 1) if top10 is not None else None,
            "volume_vs_last_week_pct": round(vol_wow) if vol_wow is not None else None,
            "coingecko_score": round(info.get("gt_score"), 1) if info.get("gt_score") else None,
            "health": {"verdict": verdict,
                       "sentence": risk.health_sentence(verdict, vol_wow, top10)},
            "liquidity_usd": round(float(a.get("reserve_in_usd") or 0)),
            "volume_24h_usd": round(float((a.get("volume_usd") or {}).get("h24") or 0)),
            "price_change_24h_pct": round(float(chg24), 1) if chg24 is not None else 0,
            "txns_24h": int(tx.get("buys", 0) + tx.get("sells", 0)),
            "risk": {"grade": ev["grade"], "score": ev["score"],
                     "flags": ev["flags"], "reasons": ev["reasons"]},
            "links": {"dexscreener": f"https://dexscreener.com/solana/{pool_addr}",
                      "explorer": f"https://solscan.io/token/{token_addr}"},
        })
    return scanned, passed


def trending_panel(cg):
    """Most active Solana pools in the last 24h. Honestly labeled as trending -
    these did NOT pass the new-pool safety scan; hard blocks still applied."""
    try:
        resp = cg.trending_pools(network="solana", include="base_token")
    except Exception:
        try:
            resp = cg.megafilter_pools(networks="solana", sort="h24_volume_usd_desc",
                                       page=1, include="base_token")
        except Exception:
            return []
    data = resp.get("data") or []
    tokens = {t["id"]: t for t in resp.get("included", []) if t.get("type") == "token"}
    out = []
    for p in data:
        a = p.get("attributes") or {}
        liq = float(a.get("reserve_in_usd") or 0)
        vol = float((a.get("volume_usd") or {}).get("h24") or 0)
        if liq < TRENDING_MIN_LIQ or vol <= 0:
            continue
        pool_addr = a.get("address")
        rel = ((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}
        token_addr = (tokens.get(rel.get("id"), {}).get("attributes", {}) or {}).get("address")
        info = {}
        if token_addr:
            try:
                info = cg.token_info(token_addr).get("data", {}).get("attributes", {})
            except Exception:
                info = {}
        top10 = None
        dist = (info.get("holders") or {}).get("distribution_percentage")
        if dist:
            top10 = float(dist.get("top_10", 0) or 0) or None
        ev = risk.evaluate_pool(a, info, top10)
        if ev["blocked"]:
            continue
        tx = (a.get("transactions") or {}).get("h24") or {}
        chg = (a.get("price_change_percentage") or {}).get("h24")
        pair = a.get("name") or "?"
        if any(ord(ch) > 126 or ord(ch) < 32 for ch in pair):
            continue  # skip lookalike-unicode spoof tickers
        symbol = pair.split("/")[0].strip()
        out.append({
            "pair": pair,
            "symbol": symbol,
            "token_address": token_addr,
            "pool_address": pool_addr,
            "image": info.get("image_url") or None,
            "liquidity_usd": round(liq),
            "volume_24h_usd": round(vol),
            "vol_liq_ratio": round(vol / liq, 2) if liq else None,
            "txns_24h": int(tx.get("buys", 0) + tx.get("sells", 0)),
            "price_change_24h_pct": round(float(chg), 1) if chg is not None else 0,
            "coingecko_score": round(info.get("gt_score"), 1) if info.get("gt_score") else None,
            "top10_holders_pct": round(top10, 1) if top10 is not None else None,
            "passes_filter": bool(liq >= config.MIN_LIQUIDITY_USD
                                  and vol >= config.MIN_VOLUME_USD),
            "risk": {"grade": ev["grade"], "score": ev["score"],
                     "flags": ev["flags"], "reasons": ev["reasons"]},
            "links": {"dexscreener": f"https://dexscreener.com/solana/{pool_addr}",
                      "explorer": f"https://solscan.io/token/{token_addr}" if token_addr else None},
        })
        if len(out) >= TRENDING_COUNT:
            break
    return out


def _panel(items):
    out = []
    for i, c in enumerate(items, 1):
        spark = (c.get("sparkline_in_7d") or {}).get("price") or []
        out.append({
            "rank": i, "symbol": (c.get("symbol") or "").upper(),
            "name": c.get("name"), "address": c.get("id"),
            "price_usd": c.get("current_price"),
            "change_24h_pct": round(c.get("price_change_percentage_24h") or 0, 1),
            "volume_24h_usd": round(c.get("total_volume") or 0),
            "market_cap_usd": round(c.get("market_cap") or 0),
            "image": c.get("image"),
            "sparkline": [round(x, 6) for x in spark[-24:]],
        })
    return out


MARKET_SOURCE = {"panels": "CoinGecko", "top": "CoinGecko"}
# How each movers column got its rows: ok, empty (a valid answer with nothing to
# show) or unavailable (the request itself failed). The page words these
# differently so an empty column is never read as "nothing moved".
MARKET_STATUS = {"gainers": "ok", "losers": "ok", "top": "ok"}


def _status(rows):
    return "ok" if rows else "empty"


def market_panels(cg):
    try:
        mkts = cg.solana_market_page()
        valid = [c for c in mkts if c.get("price_change_percentage_24h") is not None]
        source = "CoinGecko"
    except Exception:
        MARKET_SOURCE["panels"] = "GeckoTerminal"
        source = "fallback"
        try:
            rows = fallback.gt_solana_markets()
        except Exception as e:
            print(f"movers fallback failed: {e}")
            MARKET_STATUS["gainers"] = "unavailable"
            MARKET_STATUS["losers"] = "unavailable"
            return [], [], []
        valid = [c for c in rows
                 if (c.get("total_volume") or 0) >= 50_000
                 and abs(c.get("price_change_percentage_24h") or 0) <= 300
                 and " " not in (c.get("symbol") or "")
                 and 0 < len(c.get("symbol") or "") <= 12]
    up = [c for c in valid if (c.get("price_change_percentage_24h") or 0) > 0]
    down = [c for c in valid if (c.get("price_change_percentage_24h") or 0) < 0]
    gainers = _panel(sorted(up, key=lambda c: -c["price_change_percentage_24h"])[:5])
    losers = _panel(sorted(down, key=lambda c: c["price_change_percentage_24h"])[:5])
    MARKET_STATUS["gainers"] = _status(gainers)
    MARKET_STATUS["losers"] = _status(losers)
    return valid, gainers, losers


FX_CCYS = ("EUR", "IDR", "GBP", "JPY")

def fx_rates():
    """Free no-key daily FX reference rates, USD base. Frankfurter (ECB), fallback er-api."""
    try:
        j = requests.get("https://api.frankfurter.app/latest",
                         params={"from": "USD", "to": ",".join(FX_CCYS)}, timeout=15).json()
        rates = {"USD": 1.0}
        rates.update({k: float(v) for k, v in (j.get("rates") or {}).items()})
        return {"base": "USD", "rates": rates, "updated": j.get("date"),
                "source": "ECB daily reference via Frankfurter"}
    except Exception:
        pass
    try:
        j = requests.get("https://open.er-api.com/v6/latest/USD", timeout=15).json()
        allr = j.get("rates") or {}
        rates = {"USD": 1.0}
        for k in FX_CCYS:
            if k in allr:
                rates[k] = float(allr[k])
        return {"base": "USD", "rates": rates,
                "updated": j.get("time_last_update_utc"), "source": "open.er-api.com"}
    except Exception:
        return {"base": "USD", "rates": {"USD": 1.0}, "updated": None, "source": None}


def tokenized_category_ids(cg):
    """Coin ids in the tokenized-stock / RWA categories (excluded from Top 10)."""
    ids = set()
    for category in ("tokenized-stock", "real-world-assets-rwa"):
        try:
            for c in cg.markets_by_category(category):
                if c.get("id"):
                    ids.add(c["id"])
        except Exception:
            pass
    return ids


def top_market_panel(cg, limit=10, exclude_ids=()):
    """Top crypto by market cap (BTC, ETH, ...) with 24h change + sparkline.
    Tokenized/RWA-category coins are excluded - they have their own tab."""
    ex = set(exclude_ids)
    try:
        mkts = cg._get("/coins/markets", vs_currency="usd", order="market_cap_desc",
                       per_page=limit + 15, page=1, price_change_percentage="24h",
                       sparkline="true")
        valid = [c for c in mkts
                 if c.get("price_change_percentage_24h") is not None
                 and c.get("id") not in ex]
        return _panel(valid[:limit])
    except Exception:
        MARKET_SOURCE["top"] = "CoinPaprika"
        try:
            rows = fallback.paprika_markets(limit + 15)
        except Exception:
            MARKET_STATUS["top"] = "unavailable"
            return []
        valid = [c for c in rows if c.get("price_change_percentage_24h") is not None]
        return _panel(valid[:limit])


def category_panels(cg, limit=10):
    """Tokenized stocks (xStocks) and RWA categories, top by market cap."""
    out = {}
    for key, category in (("tokenized_stocks", "tokenized-stock"),
                          ("rwa_assets", "real-world-assets-rwa")):
        try:
            mkts = cg.markets_by_category(category)
            valid = [c for c in mkts if c.get("price_change_percentage_24h") is not None]
            out[key] = _panel(sorted(valid, key=lambda c: -(c.get("market_cap") or 0))[:limit])
        except Exception:
            out[key] = []
    return out


def movers_panel(cg, valid_markets):
    try:
        cats = cg.coin_categories()
    except Exception:
        cats = []
    sol_chg = movers.category_change(cats)
    picked = movers.find_movers(valid_markets, MOVER_THRESHOLD, limit=2)
    new_syms = set()
    try:
        np = cg.new_pools()
        for p in np.get("data", [])[:50]:
            new_syms.add(p["attributes"].get("name", "").split(" / ")[0].upper())
    except Exception:
        pass
    out = []
    for c in picked:
        chg1h = None
        out.append({
            "symbol": (c.get("symbol") or "").upper(),
            "name": c.get("name"),
            "image": c.get("image"),
            "address": c.get("id"),
            "change_1h_pct": round(c.get("price_change_percentage_1h_in_currency")
                                   or c.get("price_change_percentage_24h") or 0, 1),
            "explanation": movers.explain_mover(c, sol_chg, new_syms),
            "sources": [{"label": "CoinGecko market data",
                         "url": f"https://www.coingecko.com/en/coins/{c.get('id')}"}],
        })
    return out


def run(render_site=True, template="web/template.html", out="dist/index.html"):
    cg = CoinGecko()
    if not config.COINGECKO_API_KEY:
        raise SystemExit("COINGECKO_API_KEY is not set. Copy .env.example to .env and add your key.")
    try:
        scanned, passed = scan_pools(cg)
    except Exception as e:
        import requests
        if isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code in (401, 403):
            raise SystemExit(f"CoinGecko rejected the API key ({e.response.status_code}). Check COINGECKO_API_KEY in .env.")
        raise
    valid, gainers, losers = market_panels(cg)
    categories = category_panels(cg)
    mvrs = movers_panel(cg, valid)
    trending = trending_panel(cg)
    topmkt = top_market_panel(cg, exclude_ids=tokenized_category_ids(cg))
    try:
        live_rows, live_total = live.annotate_all(
            [topmkt, gainers, losers, categories["tokenized_stocks"], categories["rwa_assets"]], cg)
        print(f"live prices: {live_rows}/{live_total} rows backed by a keyless feed")
    except Exception as e:
        print(f"live price tagging skipped: {e}")
    now = dt.datetime.now(dt.timezone.utc)
    stats = {"status": "OK", "last_run": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
             "pools_scanned": scanned, "pools_passed": len(passed)}
    brief_text = brief.build_brief(stats, passed, mvrs)
    data = {
        "generated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "agent": stats,
        "filters": {"max_pool_age_hours": config.MAX_POOL_AGE_HOURS,
                    "min_liquidity_usd": config.MIN_LIQUIDITY_USD,
                    "min_volume_usd": config.MIN_VOLUME_USD,
                    "blocked_flags": config.BLOCKED_FLAGS},
        "top_gainers_24h": gainers,
        "top_losers_24h": losers,
        "fx": fx_rates(),
        "top_market": topmkt,
        "tokenized_stocks": categories["tokenized_stocks"],
        "rwa_assets": categories["rwa_assets"],
        "pools": passed,
        "trending_pools": trending,
        "movers": mvrs,
        "brief": {"date": now.date().isoformat(), "text": brief_text},
        "live": {"interval_ms": 1000, "sources": ["DexScreener", "Coinbase"]},
        "market_source": dict(MARKET_SOURCE),
        "market_status": dict(MARKET_STATUS),
    }
    if render_site and os.path.exists(template):
        render.render(template, out, data)
        print(f"site written: {out}")
    sent = brief.send_telegram(brief_text)
    print(f"brief {'sent to Telegram' if sent else '(Telegram not configured)'}:")
    print(brief_text)
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--template", default="web/template.html")
    ap.add_argument("--out", default="dist/index.html")
    args = ap.parse_args()
    run(render_site=not args.no_render, template=args.template, out=args.out)

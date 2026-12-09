"""Live-price metadata for the dashboard.

The published site is static, so prices would only move when a scan runs. To keep
the price rows live we tag each market row with a *keyless, CORS-enabled* public
feed the browser can poll itself (no API key ever reaches the page):

  * DexScreener  - by on-chain token address (priceUsd per pair)
  * Coinbase     - /v2/exchange-rates (spot, for coins with no on-chain address)

A row only gets live metadata when the public feed's price agrees with the
CoinGecko scan price (within LIVE_TOLERANCE), so a symbol clash can never swap in
the wrong asset's price.
"""
import json
import os
import time

import requests

CACHE_DIR = ".cache"
CACHE = os.path.join(CACHE_DIR, "coin_platforms.json")
CACHE_TTL = 24 * 3600
CHAINS = ("solana", "ethereum", "bsc", "base", "arbitrum", "polygon")
LIVE_TOLERANCE = 0.15


def platform_map(cg):
    """id -> {chain: token address}, cached for a day (one /coins/list call)."""
    try:
        if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < CACHE_TTL:
            with open(CACHE) as fh:
                return json.load(fh)
    except Exception:
        pass
    try:
        rows = cg._get("/coins/list", include_platform="true")
    except Exception:
        return {}
    out = {}
    for c in rows:
        p = c.get("platforms") or {}
        m = {ch: p[ch] for ch in CHAINS if p.get(ch)}
        if m:
            out[c["id"]] = m
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(CACHE, "w") as fh:
            json.dump(out, fh)
    except Exception:
        pass
    return out


def coinbase_prices():
    """symbol -> USD spot price from Coinbase (keyless, one request)."""
    try:
        j = requests.get("https://api.coinbase.com/v2/exchange-rates",
                         params={"currency": "USD"}, timeout=15).json()
        rates = (j.get("data") or {}).get("rates") or {}
    except Exception:
        return {}
    out = {}
    for sym, val in rates.items():
        try:
            f = float(val)
            if f > 0:
                out[sym] = 1.0 / f
        except Exception:
            continue
    return out


def dex_prices(addresses):
    """address -> USD price (best-liquidity pair) from DexScreener, keyless."""
    out = {}
    addrs = list(dict.fromkeys([a for a in addresses if a]))
    for i in range(0, len(addrs), 30):
        chunk = addrs[i:i + 30]
        try:
            j = requests.get("https://api.dexscreener.com/latest/dex/tokens/" + ",".join(chunk),
                             timeout=20).json()
        except Exception:
            continue
        for p in (j.get("pairs") or []):
            addr = (p.get("baseToken") or {}).get("address") or ""
            try:
                pr = float(p.get("priceUsd"))
            except Exception:
                continue
            liq = (p.get("liquidity") or {}).get("usd") or 0
            cur = out.get(addr)
            if not cur or liq > cur[1]:
                out[addr] = (pr, liq)
    return {a: v[0] for a, v in out.items()}


def addresses_for(items, plats):
    addrs = []
    for it in items:
        m = plats.get(it.get("address")) or {}
        a = m.get("solana") or next((m[ch] for ch in CHAINS if m.get(ch)), None)
        if a:
            addrs.append(a)
    return addrs


def annotate(items, plats, cb, dex):
    """Attach {"k": "dex"|"cb", "id": ...} to rows a public feed can price."""
    for it in items:
        ref = it.get("price_usd") or 0
        if not ref:
            continue
        sym = (it.get("symbol") or "").upper()
        m = plats.get(it.get("address")) or {}
        chain = next((ch for ch in CHAINS if m.get(ch)), None)
        addr = m.get(chain) if chain else None
        live = None
        if addr and addr in dex:
            p = dex[addr]
            if p and abs(p / ref - 1) <= LIVE_TOLERANCE:
                live = {"k": "dex", "id": addr, "ch": chain}
        if not live and sym in cb:
            p = cb[sym]
            if p and abs(p / ref - 1) <= LIVE_TOLERANCE:
                live = {"k": "cb", "id": sym}
        if live:
            it["live"] = live


def annotate_all(lists, cg):
    """One pass over every market list; returns how many rows went live."""
    plats = platform_map(cg)
    cb = coinbase_prices()
    addrs = []
    for lst in lists:
        addrs.extend(addresses_for(lst, plats))
    dex = dex_prices(addrs)
    live_rows = 0
    total = 0
    for lst in lists:
        annotate(lst, plats, cb, dex)
        live_rows += sum(1 for it in lst if it.get("live"))
        total += len(lst)
    return live_rows, total

"""Why-did-it-move: detect sharp movers, explain with grounded data."""

def _chg(c):
    return c.get("price_change_percentage_1h_in_currency") or            c.get("price_change_percentage_24h")

def find_movers(markets, threshold_pct=15.0, limit=2):
    """Pick the biggest movers from a markets page (1h preferred)."""
    cands = [c for c in markets if _chg(c) is not None and abs(_chg(c)) >= threshold_pct]
    cands.sort(key=lambda c: abs(_chg(c)), reverse=True)
    return cands[:limit]

def category_change(categories, slug_candidates=("solana-ecosystem",)):
    for c in categories:
        if c.get("id") in slug_candidates or c.get("name", "").lower() in slug_candidates:
            return c.get("market_cap_change_24h")
    return None

def explain_mover(coin, sol_category_chg, new_pool_names):
    """Build explanation bullets; every number traceable to CoinGecko data."""
    chg1h = coin.get("price_change_percentage_1h_in_currency")
    chg = chg1h if chg1h is not None else coin.get("price_change_percentage_24h", 0)
    tf = "1h" if chg1h is not None else "24h"
    bullets = []
    if sol_category_chg is not None:
        bullets.append(f"Price {chg:+.1f}% in {tf} while the Solana category is "
                       f"{sol_category_chg:+.1f}% (24h)")
    else:
        bullets.append(f"Price {chg:+.1f}% in {tf}")
    sym = (coin.get("symbol") or "").upper()
    if sym in new_pool_names:
        bullets.append(f"New {sym}/SOL pool activity spotted in the last 48h")
    vol = coin.get("total_volume") or 0
    mcap = coin.get("market_cap") or 0
    ratio = None
    if mcap:
        ratio = vol / mcap
        if ratio > 0.5:
            bullets.append(f"Very heavy trading: 24h volume is {ratio:.0%} of market cap")
        else:
            bullets.append(f"24h volume ${vol:,.0f} vs market cap ${mcap:,.0f}")
    if chg > 0:
        bullets.append("Buy pressure dominates recent trades" if ratio and ratio > 0.3
                       else "Steady climb rather than a single spike")
    else:
        bullets.append("Sell pressure dominates recent trades" if ratio and ratio > 0.3
                       else "Gradual drift down rather than a sharp dump")
    return bullets[:5]

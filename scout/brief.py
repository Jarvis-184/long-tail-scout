"""Daily Telegram brief text + optional delivery."""
import requests
from . import config

def build_brief(stats, pools, movers):
    lines = [f"Scanned {stats['pools_scanned']:,} new Solana pools. "
             f"{stats['pools_passed']} passed."]
    if pools:
        best = max(pools, key=lambda p: p["risk"]["score"])
        lines.append(f"Safest: {best['pair']} ({best['risk']['grade']}, "
                     f"liq ${best['liquidity_usd']/1000:.1f}k).")
    if movers:
        m = max(movers, key=lambda x: abs(x["change_1h_pct"]))
        lines.append(f"Biggest mover: {m['symbol']} {m['change_1h_pct']:+.1f}%.")
    return "\n".join(lines)

def send_telegram(text):
    """Send via bot if configured; otherwise return False (caller prints)."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    r = requests.post(url, json={"chat_id": config.TELEGRAM_CHAT_ID, "text": text},
                      timeout=20)
    r.raise_for_status()
    return True

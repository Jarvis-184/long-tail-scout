"""Risk rules: grade pools A-D with plain-language reasons."""
from . import config

def evaluate_pool(pool, token_info, top10_pct):
    """pool: megafilter attributes; token_info: /tokens/{addr}/info attributes;
    top10_pct: float or None. Returns dict(grade, score, flags, reasons)."""
    flags, reasons, deductions = [], [], 0

    liq = float(pool.get("reserve_in_usd") or 0)
    vol = float((pool.get("volume_usd") or {}).get("h24") or 0)
    tx = (pool.get("transactions") or {}).get("h24") or {}
    tx_count = int(tx.get("buys", 0) + tx.get("sells", 0))
    gt = (token_info or {}).get("gt_score")
    holders = (token_info or {}).get("holders")
    def _flag_active(v):
        # GeckoTerminal answers vary: true/false, "yes"/"no", an address, or null.
        if v is True:
            return True
        if v in (None, False, "", 0):
            return False
        return str(v).strip().lower() not in ("no", "false", "none", "null", "0", "unknown")

    mint_auth = _flag_active((token_info or {}).get("mint_authority"))
    freeze_auth = _flag_active((token_info or {}).get("freeze_authority"))
    honeypot_raw = (token_info or {}).get("is_honeypot")
    honeypot = honeypot_raw is True or str(honeypot_raw).strip().lower() in ("yes", "true", "1")

    # hard blocks
    if mint_auth:
        flags.append({"code": "MINT_AUTHORITY_ACTIVE", "label": "Mint authority active",
                      "severity": "high"})
        reasons.append("Creator can still mint unlimited new tokens")
        deductions += 45
    else:
        reasons.append("No mint authority - supply is fixed")
    if freeze_auth:
        flags.append({"code": "FREEZE_AUTHORITY_ACTIVE", "label": "Freeze authority active",
                      "severity": "high"})
        reasons.append("Creator can freeze token accounts")
        deductions += 45
    if honeypot is True:
        flags.append({"code": "HONEYPOT", "label": "Honeypot suspected", "severity": "high"})
        reasons.append("Scanners flag this token as a possible honeypot")
        deductions += 60

    # soft checks
    if liq < config.MIN_LIQUIDITY_USD:
        flags.append({"code": "LOW_LIQUIDITY", "label": "Thin liquidity", "severity": "medium"})
        reasons.append(f"Liquidity ${liq:,.0f} is below the ${config.MIN_LIQUIDITY_USD:,} minimum")
        deductions += 25
    else:
        reasons.append(f"Liquidity ${liq:,.0f} above ${config.MIN_LIQUIDITY_USD:,} minimum")
    if vol < config.MIN_VOLUME_USD:
        flags.append({"code": "LOW_VOLUME", "label": "Low trading volume", "severity": "low"})
        deductions += 10
    if top10_pct is not None and top10_pct > config.TOP10_HOLDERS_WARN_PCT:
        flags.append({"code": "TOP10_CONCENTRATION", "label": f"Top 10 hold {top10_pct:.0f}%",
                      "severity": "high" if top10_pct > config.TOP10_HOLDERS_RED_PCT else "medium"})
        reasons.append(f"Top 10 holders own {top10_pct:.0f}% (above {config.TOP10_HOLDERS_WARN_PCT:.0f}% limit)")
        deductions += 25
    elif top10_pct is not None:
        reasons.append(f"Top 10 holders own {top10_pct:.0f}% (below {config.TOP10_HOLDERS_WARN_PCT:.0f}% limit)")
    else:
        flags.append({"code": "TOP10_UNKNOWN", "label": "Holder data unavailable",
                      "severity": "low"})
        reasons.append("Top holder concentration could not be verified")
        deductions += config.TOP10_UNKNOWN_PENALTY
    if gt is not None and gt < config.GT_SCORE_BAD:
        flags.append({"code": "LOW_GT_SCORE", "label": "Low GT score", "severity": "medium"})
        deductions += 25
    elif gt is not None and gt < config.GT_SCORE_WARN:
        flags.append({"code": "LOW_GT_SCORE", "label": "Low GT score", "severity": "medium"})
        deductions += 15
    elif gt is None:
        flags.append({"code": "GT_SCORE_UNKNOWN", "label": "Token quality score unavailable",
                      "severity": "low"})
        deductions += config.GT_UNKNOWN_PENALTY
    if tx_count and tx_count < config.MIN_TX_24H:
        flags.append({"code": "LOW_ACTIVITY", "label": "Very few trades", "severity": "low"})
        reasons.append(f"Only {tx_count:,} transactions in 24h")
        deductions += 10
    elif tx_count:
        reasons.append(f"{tx_count:,} transactions in 24h")

    score = max(0, min(100, 100 - deductions))
    grade = ("A" if score >= config.GRADE_A_MIN else "B" if score >= config.GRADE_B_MIN
             else "C" if score >= config.GRADE_C_MIN else "D")

    blocked = any(f["code"] in config.BLOCKED_FLAGS or f["code"] == "HONEYPOT" for f in flags)
    return {"grade": grade, "score": score, "flags": flags,
            "reasons": reasons[:6], "blocked": blocked}

def health_sentence(verdict, volume_vs_week_pct, top10_pct):
    """One beginner-friendly sentence summarizing pool health."""
    parts = []
    if volume_vs_week_pct is not None:
        if volume_vs_week_pct >= 20:
            parts.append(f"Volume up {volume_vs_week_pct:.0f}% vs the prior week - activity is picking up")
        elif volume_vs_week_pct <= -20:
            parts.append(f"Volume down {abs(volume_vs_week_pct):.0f}% vs last week - activity is cooling")
        else:
            parts.append("Volume is steady vs last week")
    if top10_pct is not None and top10_pct > config.TOP10_HOLDERS_WARN_PCT:
        parts.append(f"watch out: top 10 hold {top10_pct:.0f}%")
    if verdict == "Healthy":
        return ". ".join(parts) if parts else "No red flags spotted in the basics"
    if verdict == "Watch":
        return (". ".join(parts) or "Some caution signs") 
    return (". ".join(parts) or "Multiple risk flags") 

def verdict_for_grade(grade):
    return {"A": "Healthy", "B": "Healthy", "C": "Watch", "D": "Risky"}[grade]

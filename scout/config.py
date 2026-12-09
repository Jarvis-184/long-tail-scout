"""Environment-driven configuration. No secrets in code."""
import os

def _load_dotenv(path=".env"):
    """Minimal .env loader: real environment variables always win."""
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if v:
            os.environ.setdefault(k, v)

_load_dotenv()

COINGECKO_API_KEY = os.environ.get("COINGECKO_API_KEY", "")
SOLANA_RPC_URL = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

CG_BASE = "https://pro-api.coingecko.com/api/v3"

# Scout filter rules (beginner-safe defaults)
MAX_POOL_AGE_HOURS = 48
MIN_LIQUIDITY_USD = 10_000
MIN_VOLUME_USD = 2_500
TOP10_HOLDERS_WARN_PCT = 30.0
TOP10_HOLDERS_RED_PCT = 50.0
TOP10_UNKNOWN_PENALTY = 10
GT_SCORE_GOOD = 75.0
GT_SCORE_WARN = 60.0
GT_SCORE_BAD = 40.0
GT_UNKNOWN_PENALTY = 10
MIN_TX_24H = 100
GRADE_A_MIN = 88
GRADE_B_MIN = 75
GRADE_C_MIN = 55
BLOCKED_FLAGS = ["MINT_AUTHORITY_ACTIVE", "FREEZE_AUTHORITY_ACTIVE"]

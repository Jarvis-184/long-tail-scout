"""Direct Solana RPC checks: mint/freeze authority read from chain.
This is our on-chain ground truth, independent of any API label."""
import requests
from . import config

def get_mint_authorities(mint_address, rpc_url=None):
    """Return (mint_authority, freeze_authority) or (None, None) when revoked.
    Uses jsonParsed getAccountInfo on the SPL mint account."""
    url = rpc_url or config.SOLANA_RPC_URL
    body = {
        "jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
        "params": [mint_address, {"encoding": "jsonParsed"}],
    }
    try:
        r = requests.post(url, json=body, timeout=20)
        r.raise_for_status()
        info = (r.json().get("result") or {}).get("value")
        if not info:
            return None, None
        parsed = info.get("data", {}).get("parsed", {}).get("info", {})
        return parsed.get("mintAuthority"), parsed.get("freezeAuthority")
    except Exception:
        return "unknown", "unknown"


def top10_pct_from_chain(mint_address, rpc_url=None):
    """Sum the 10 largest SPL token accounts as % of total supply. None on failure."""
    url = rpc_url or config.SOLANA_RPC_URL
    def rpc(method, params):
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1,
                                     "method": method, "params": params}, timeout=20)
        r.raise_for_status()
        return r.json().get("result")
    import time
    try:
        supply = float((rpc("getTokenSupply", [mint_address]) or {})
                       .get("value", {}).get("uiAmount") or 0)
        if supply <= 0:
            return None
        # public RPCs rate-limit this call hard; retry a few times, then give up
        accounts = []
        for attempt in range(2):
            try:
                accounts = (rpc("getTokenLargestAccounts", [mint_address]) or {}).get("value") or []
                break
            except Exception:
                time.sleep(2)
        if not accounts:
            return None
        top = sum(float(a.get("uiAmount") or 0) for a in accounts[:10])
        return round(top / supply * 100, 1)
    except Exception:
        return None

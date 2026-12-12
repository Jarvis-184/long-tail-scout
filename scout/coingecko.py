"""CoinGecko API client. Works with an Analyst key, and without any key
(onchain data from GeckoTerminal, market data from the public CoinGecko API)."""
import time
import requests
from . import config

GT_BASE = "https://api.geckoterminal.com/api/v2"
CG_PUBLIC = "https://api.coingecko.com/api/v3"


class CoinGecko:
    def __init__(self, api_key=None, base=None):
        key = api_key if api_key is not None else config.COINGECKO_API_KEY
        self.keyless = not bool(key)
        self.base = (base or config.CG_BASE).rstrip("/")
        self.oc = self.base
        self.session = requests.Session()
        self.session.headers["Accept"] = "application/json"
        if key:
            self.session.headers["x-cg-pro-api-key"] = key
        else:
            self.base = CG_PUBLIC
            self.oc = GT_BASE
            self.session.headers["Accept"] = "application/json;version=20230302"
        self._oc_wait = 2.2 if self.keyless else 0.0
        self._cg_wait = 6.5 if self.keyless else 0.0
        self._last = {"oc": 0.0, "cg": 0.0}

    def _throttle(self, lane):
        wait = self._oc_wait if lane == "oc" else self._cg_wait
        if wait:
            gap = time.time() - self._last[lane]
            if gap < wait:
                time.sleep(wait - gap)
        self._last[lane] = time.time()

    def _get(self, path, **params):
        lane = "oc" if path.startswith("/onchain") else "cg"
        self._throttle(lane)
        base = self.oc if lane == "oc" else self.base
        if lane == "oc" and self.keyless:
            path = path.replace("/onchain", "", 1)
        delay = 8.0
        for attempt in range(5):
            r = self.session.get(base + path, params=params, timeout=30)
            if r.status_code in (429, 503) and attempt < 4:
                time.sleep(delay)
                delay *= 1.8
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()

    def megafilter_pools(self, networks="solana", page=1, sort=None, **filters):
        if self.keyless:
            if sort == "pool_created_at_desc":
                return self._get(f"/onchain/networks/{networks}/new_pools", page=page)
            params = {"page": page}
            if sort:
                params["sort"] = sort
            return self._get(f"/onchain/networks/{networks}/pools", **params)
        params = {"networks": networks, "page": page}
        if sort:
            params["sort"] = sort
        params.update(filters)
        return self._get("/onchain/pools/megafilter", **params)

    def new_pools(self, network="solana", page=1):
        return self._get(f"/onchain/networks/{network}/new_pools", page=page)

    def pool(self, address, network="solana"):
        return self._get(f"/onchain/networks/{network}/pools/{address}")

    def pool_info(self, address, network="solana"):
        return self._get(f"/onchain/networks/{network}/pools/{address}/info")

    def token_info(self, address, network="solana"):
        return self._get(f"/onchain/networks/{network}/tokens/{address}/info")

    def top_holders(self, address, network="solana", holders=40):
        if self.keyless:
            raise RuntimeError("top_holders is pro-only; caller falls back to info/on-chain")
        return self._get(f"/onchain/networks/{network}/tokens/{address}/top_holders",
                         holders=holders)

    def trending_pools(self, network="solana", **params):
        return self._get(f"/onchain/networks/{network}/trending_pools", **params)

    def insights(self, coin_id=None, **params):
        if self.keyless:
            return {}
        if coin_id:
            params["coin_id"] = coin_id
        return self._get("/insights", **params)

    def solana_market_page(self, page=1, per_page=250):
        return self._get("/coins/markets", vs_currency="usd",
                         category="solana-ecosystem", order="volume_desc",
                         per_page=per_page, page=page,
                         price_change_percentage="1h,24h", sparkline="true")

    def coin_categories(self):
        return self._get("/coins/categories")

    def markets_by_category(self, category, per_page=50):
        return self._get("/coins/markets", vs_currency="usd",
                         category=category, order="market_cap_desc",
                         per_page=per_page, page=1,
                         price_change_percentage="1h,24h", sparkline="true")

"""Thin CoinGecko API client (Analyst plan endpoints)."""
import time
import requests
from . import config

class CoinGecko:
    def __init__(self, api_key=None, base=None):
        self.base = (base or config.CG_BASE).rstrip("/")
        self.session = requests.Session()
        key = api_key if api_key is not None else config.COINGECKO_API_KEY
        if key:
            self.session.headers["x-cg-pro-api-key"] = key

    def _get(self, path, **params):
        r = self.session.get(self.base + path, params=params, timeout=30)
        r.raise_for_status()
        return r.json()

    # --- onchain (GeckoTerminal-backed) ---
    def megafilter_pools(self, networks="solana", page=1, sort=None, **filters):
        """Query pools across networks with filters. filters are passed as-is,
        e.g. tx_count_24h_min=100, reserve_in_usd_min=5000."""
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
        return self._get(f"/onchain/networks/{network}/tokens/{address}/top_holders",
                         holders=holders)

    def trending_pools(self, network="solana", **params):
        return self._get(f"/onchain/networks/{network}/trending_pools", **params)

    # --- market data ---
    def insights(self, coin_id=None, **params):
        if coin_id:
            params["coin_id"] = coin_id
        return self._get("/insights", **params)

    def solana_market_page(self, page=1, per_page=250):
        """Solana-ecosystem coins with 24h change + 7d sparkline."""
        return self._get("/coins/markets", vs_currency="usd",
                         category="solana-ecosystem", order="volume_desc",
                         per_page=per_page, page=page,
                         price_change_percentage="1h,24h", sparkline="true")

    def coin_categories(self):
        return self._get("/coins/categories")

    def markets_by_category(self, category, per_page=50):
        """Top coins of a CoinGecko category by market cap, with 24h change + sparkline."""
        return self._get("/coins/markets", vs_currency="usd",
                         category=category, order="market_cap_desc",
                         per_page=per_page, page=1,
                         price_change_percentage="1h,24h", sparkline="true")

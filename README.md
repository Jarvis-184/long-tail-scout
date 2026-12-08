# Long Tail Scout

Solana new-pool safety & momentum monitor, powered by CoinGecko.

Every day hundreds of new token pools launch on Solana. Long Tail Scout scans the
freshest DEX pools, filters out obvious traps (mintable/freezable tokens, dust
liquidity, known honeypots), grades the survivors A (safest) to D (high risk),
explains the biggest price movers in plain English, and publishes everything to a
beginner-friendly dashboard plus a daily Telegram brief.

**Live demo:** https://jarvis-184.github.io/long-tail-scout/

Built for the CoinGecko Long Tail Hackathon — *AI Agents with CoinGecko Data* track.

---

## What it does

1. **Scans the newest Solana pools** (last 48 hours) via the GeckoTerminal
   megafilter endpoint, including blocked quote tokens (pools that aggregators
   already refuse to list).
2. **Filters out the junk**: pool age under 48h, liquidity >= $5,000,
   24h volume >= $1,000, quote token in a known-safe set (SOL/USDC/USDT/PUMP).
3. **Deep-checks each survivor** with the CoinGecko Onchain token-info endpoint:
   mint authority, freeze authority, GT score, honeypot flag, holder stats.
4. **Grades risk 0-100 with an A-D letter** from transparent rules
   (`scout/risk.py`): mint authority still live, freeze authority still live,
   honeypot label, top-10 holder concentration, low GT score, thin liquidity.
   Every flag on the dashboard maps to one of these rules.
5. **Explains why the top 1-hour movers moved** — price change vs. the Solana
   category, volume vs. market cap, spike shape — with the CoinGecko market data
   cited as the source of every number.
6. **Publishes** a static dashboard (`dist/index.html`, data injected as
   `window.SCOUT_DATA`) and a daily brief (printed, or sent to Telegram when a
   bot token is configured).

Honest by design: when CoinGecko has not indexed a brand-new token's holder data
yet, the dashboard shows "—" instead of inventing a number. An on-chain fallback
(Solana RPC `getTokenLargestAccounts`) fills top-10 holder concentration when the
public RPC allows it.

## Data sources

- **CoinGecko API (Analyst plan)** — `/onchain/networks/solana/pools/megafilter`,
  `/onchain/networks/solana/tokens/{address}/info`,
  `/onchain/networks/solana/tokens/{address}/top_holders`,
  `/coins/markets` (Solana ecosystem), `/coins/categories`, `/search/trending`.
- **Solana JSON-RPC** — optional on-chain fallback for holder concentration.
- No trade execution, no wallet keys, read-only everywhere.

## Run it

```bash
git clone https://github.com/Jarvis-184/long-tail-scout.git
cd long-tail-scout
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add your CoinGecko API key
python3 -m scout.main       # one full scan, writes dist/index.html + brief
```

Open `dist/index.html` in a browser. To rebuild the site from a previous run's
data, the render step is pure: `scout/render.py` replaces the `window.SCOUT_DATA`
block inside `web/template.html`.

Optional Telegram delivery: set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in
`.env` and the daily brief is sent instead of only printed.

## Repo layout

```
scout/
  main.py         one scan run: pools, risk grades, movers, brief, site data
  config.py       thresholds (age, liquidity, volume, quote-token allowlist)
  coingecko.py    CoinGecko / GeckoTerminal API client (key via env var)
  solana_rpc.py   on-chain fallback: mint/freeze authority, top-10 holders
  risk.py         the scoring rules — every dashboard flag lives here
  movers.py       why-did-it-move explanations, every number cited
  brief.py        daily brief text + optional Telegram send
  render.py       injects SCOUT_DATA into the dashboard template
web/template.html dashboard UI (static, no build step, no tracking)
docs/             latest published dashboard (GitHub Pages)
```

## Limits, stated plainly

- Holder data for tokens younger than ~1 hour is often not indexed yet; the
  dashboard shows "—" rather than a fake zero.
- Public Solana RPC endpoints rate-limit `getTokenLargestAccounts` hard; the
  on-chain fallback is best-effort and the run never fails because of it.
- The scout is a filter and an explainer, not financial advice. A grade A pool
  can still go to zero.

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
2. **Filters out the junk**: pool age under 48h, liquidity >= $10,000,
   24h volume >= $2,500, quote token in a known-safe set (SOL/USDC/USDT/PUMP).
   Missing data costs points instead of passing silently: unknown top-10 holder
   concentration -10, unknown token-quality (GT) score -10, fewer than 100
   trades in 24h -10. Letter bands: A >= 88, B >= 75, C >= 55, else D.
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
7. **Keeps itself current**: prices stream live in the browser from free keyless
   feeds. The pool safety scan is refreshed hourly by the author's scheduler,
   which commits the new data; the dashboard always shows when the last scan ran
   ("Updated X min ago"), so the age of the safety data is visible, never hidden.

## Dashboard features

- **Top 10 Crypto by Market Cap** (BTC, ETH, ...; tokenized/RWA-category coins
  are excluded here and shown in their own tab), two-column, tap any row for a
  detail sheet with chart, stats and sources.
- **Top 5 Movers (24h)** on Solana, **Tokenized Stocks & RWA** (10 each),
  **Why Did It Move?** 1-hour mover explanations with cited sources.
- **Live prices** under every percentage in the Top 10, Top 5 Movers and
  Tokenized Stocks & RWA rows, streamed in the browser from free keyless feeds
  (Coinbase WebSocket for majors, DexScreener every 60 seconds for Solana tokens
  and tokenized stocks), cross-checked against the scan price before display. A
  **Live On/Off toggle** in the LIVE PRICE card stops all of it: about 3 MB per
  hour while on, zero network requests while off, and the choice is remembered
  on the device. The label always says which price is which: LAST SCAN for the
  hourly data, LIVE PRICE for the streamed one.
- **New Pools Passed**: full safety cards with score, flags, reasons, holder
  stats and DexScreener/Solscan links.
- **Trending on Solana (24h)**: the 3 most traded pools, clearly labeled "by
  activity, not safety", each with a live risk grade and a "Lolos filter"
  badge when it also meets the safety numbers.
- **LP Helper**: liquidity, 24h volume, volume/liquidity ratio (fee-yield
  hint), price swing, impermanent-loss warning and a verified DEX link per
  pool. Display only - no wallet connection, no custody, no transactions.
- **Currency selector** (USD/EUR/GBP/IDR/JPY): every price, liquidity, volume
  and market cap figure converts using free daily reference rates
  (Frankfurter/ECB, fallback open.er-api.com); choice persists in localStorage.
- **Token search, watchlist stars (localStorage), tap-to-open detail sheets,
  "Updated X min ago" indicator, mobile bottom tab bar** (6 tabs).
- **Honest empty states**: when no new pool clears the safety bar, the
  dashboard says so and explains that the filter is doing its job.

Honest by design: when CoinGecko has not indexed a brand-new token's holder data
yet, the dashboard shows "—" instead of inventing a number. An on-chain fallback
(Solana RPC `getTokenLargestAccounts`) fills top-10 holder concentration when the
public RPC allows it.

## Data sources

- **CoinGecko API (Analyst plan)** — `/onchain/networks/solana/pools/megafilter`,
  `/onchain/networks/solana/tokens/{address}/info`,
  `/onchain/networks/solana/tokens/{address}/top_holders`,
  `/onchain/networks/solana/trending_pools`,
  `/coins/markets` (global top-10, Solana ecosystem, tokenized-stock and
  real-world-assets-rwa categories), `/search/trending`.
- **Frankfurter (ECB reference rates, no key)** — daily FX for the currency
  selector, with open.er-api.com as fallback.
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
  live.py         live-price tagging: Coinbase REST cross-check, DexScreener
                  quotes, platform map cache, 15% tolerance vs the scan price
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
- Live prices cover the tokens that have a free keyless public feed. Rows without
  one keep the scan price and are not labelled live.
- The hourly refresh runs outside the browser, on the author's scheduler, which
  commits the new scan to the repo. Opening the page never triggers a rescan, so a
  static host is enough. It is not a server that runs inside the repo: if the
  scheduler has not run, the data is older, and the "Updated X min ago" label says
  so instead of pretending otherwise.

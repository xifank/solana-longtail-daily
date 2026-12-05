# Solana Long-Tail Daily

A daily market brief and dashboard for the **CoinGecko Long Tail —
Analytics, Data & Media** track.

Headline dashboards watch the top 25. This tool watches everything after
that: the Solana-ecosystem long tail. One run produces

- `output/report-YYYY-MM-DD.md` — a readable daily brief, and
- `output/index.html` — a static dashboard (no JavaScript, no build step;
  open it in any browser or host it anywhere).

Each edition covers the day's top gainers and losers in the long tail,
**volume anomalies** (coins whose 24h volume is a large multiple of their
market cap — the earliest sign something is happening), brand-new Solana
DEX pools, and trending pools, with SOL as market context. Every edition
states its sources and generation time, and the generator submits sample
output (in `output/`) alongside the tool, as the track requires.

## Quick start

```bash
python3 daily_report.py
# -> output/report-YYYY-MM-DD.md and output/index.html
```

No dependencies beyond Python 3.10+ (standard library only), no API key
required. Run it daily (cron, GitHub Actions, …) to build the series.

## How CoinGecko API is used

CoinGecko data drives every number on the page:

- **CoinGecko `/coins/markets`** with `category=solana-ecosystem` (250
  coins, market-cap order, 24h/7d change windows) is the dataset the long
  tail is carved from and all rankings are computed on.
- **GeckoTerminal API** (CoinGecko's on-chain data product) supplies the
  Solana DEX layer the CEX-side API can't see: `/networks/solana/new_pools`
  and `/networks/solana/trending_pools`.

The tool runs on the free tiers; setting `COINGECKO_API_KEY` (Demo or the
hackathon Analyst key) raises rate limits — see `.env.example`. Keys are
read from the environment only, never written to disk or output.

## How Solana is used

Solana is the subject and the filter, end to end:

- The universe is the **Solana ecosystem** category plus Solana-network
  DEX pools from GeckoTerminal — pool creation times, reserve liquidity
  and 24h pool volume are Solana on-chain data.
- "Long tail" is defined on Solana market structure (rank #26+ within the
  Solana ecosystem, with a minimum-volume liveness filter), which is where
  Solana's launchpad-driven token churn actually shows up.

## Screenshots

_Screenshots of the generated dashboard to be added before submission
(required: 2–4). A sample generated edition is committed under `output/`._

## What was built during the hackathon

Everything in this repo was built from scratch during the Long Tail
hackathon (December 2026).

## Attribution

Data powered by CoinGecko API and GeckoTerminal.

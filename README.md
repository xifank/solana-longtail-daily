# Solana Long-Tail Daily

A daily market brief and dashboard for the **CoinGecko Long Tail —
Analytics, Data & Media** track.

Headline dashboards watch the top 25. This tool watches everything after
that: the Solana-ecosystem long tail. One run produces

- `output/report-YYYY-MM-DD.md` — a readable daily brief, and
- `output/index.html` — a static dashboard (no JavaScript, no build step;
  open it in any browser or host it anywhere).

Each edition covers the day's top gainers and losers in the long tail on
both a **24h and a 7d** horizon, a **7-day volume trend** for SOL,
**volume anomalies** (coins whose 24h volume is a large multiple of their
market cap — the earliest sign something is happening), brand-new Solana
DEX pools, and trending pools, with SOL as market context. Every edition
states its sources and generation time (the dashboard carries the
CoinGecko attribution in its header), and the generator submits sample
output (in `output/`) alongside the tool, as the track requires.

## Installation

Requirements: Python 3.10+ (standard library only — nothing to pip install).

```bash
git clone https://github.com/xifank/solana-longtail-daily.git
cd solana-longtail-daily
python3 daily_report.py
# -> output/report-YYYY-MM-DD.md and output/index.html
```

Run it daily (cron, GitHub Actions, …) to build the series.

### Configuration (optional)

No API key is required — the generator runs end-to-end on the free tiers
(with built-in 429 backoff). To raise rate limits, copy `.env.example`
to `.env`, fill in your own key, and load it into your shell environment
before running:

```bash
cp .env.example .env        # then edit in your key
export $(grep -v '^#' .env | xargs)
```

`.env.example` documents the supported variables: `COINGECKO_API_KEY`
(CoinGecko Demo or hackathon Analyst key) and `COINGECKO_API_BASE`
(Pro API host override). Keys are read from the environment only, never
written to disk or output. Never commit a real key.

**Live dashboard:** the generated edition is published via GitHub Pages at
https://xifank.github.io/solana-longtail-daily/output/

## How CoinGecko API is used

CoinGecko data drives every number on the page:

- **CoinGecko `/coins/markets`** with `category=solana-ecosystem` (250
  coins, market-cap order, 24h/7d change windows) is the dataset the long
  tail is carved from and all rankings (24h and 7d) are computed on.
- **CoinGecko `/coins/solana/market_chart`** (7 days of rolling 24h
  volumes, sampled once per UTC day) produces the 7-day volume-trend
  section: daily SOL volume plus a second-half vs first-half comparison.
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

## Example output

- Sample generated edition: [output/report-2026-12-05.md](output/report-2026-12-05.md)
  and the matching dashboard source [output/index.html](output/index.html)
  (live at https://xifank.github.io/solana-longtail-daily/output/).

## Screenshots

Rendered from the actual generated edition above:

![Daily report, terminal view](screenshots/report-terminal.png)

![24h movers drawn from the daily report data](screenshots/dashboard-movers.png)

## What was built during the hackathon

Everything in this repo was built from scratch during the Long Tail
hackathon (December 2026).

## Attribution

Data powered by CoinGecko API and GeckoTerminal.

#!/usr/bin/env python3
"""Solana Long-Tail Market Daily — report + dashboard generator.

Pulls one day of Solana long-tail market data from the CoinGecko API and
GeckoTerminal (CoinGecko's on-chain data product), and writes:

  output/report-YYYY-MM-DD.md   - a readable daily brief in Markdown
  output/index.html             - a static dashboard (no JS, no build step)

"Long tail" here = Solana-ecosystem coins outside the top 25 by market
cap: the movers, volume anomalies and brand-new DEX pools that headline
numbers hide. Every section names its source and fetch time.

Free tiers only, no API key required (COINGECKO_API_KEY optional).
Stdlib only. Python 3.10+.
"""

from __future__ import annotations

import html
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

CG_BASE = os.environ.get("COINGECKO_API_BASE", "https://api.coingecko.com/api/v3")
CG_KEY = os.environ.get("COINGECKO_API_KEY", "")
CG_BASE_EXPLICIT = "COINGECKO_API_BASE" in os.environ
CG_ROUTE = None  # cached (base, header-name) once a route answers
GT_BASE = "https://api.geckoterminal.com/api/v2"
UA = {"User-Agent": "longtail-daily/0.1 (Superteam Long Tail hackathon)"}
MIN_VOLUME = 50_000  # USD 24h volume floor for mover rankings


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def http_get_json(url: str, headers: dict | None = None, retries: int = 4):
    hdrs = dict(UA)
    if headers:
        hdrs.update(headers)
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 503) and attempt < retries - 1:
                time.sleep(10 * (2 ** attempt))
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(5 * (2 ** attempt))
                continue
            raise
    raise last_err


def _cg_routes():
    """(base, header-name) candidates for this key, in try order.

    Analyst/Pro keys only work on pro-api.coingecko.com with
    x-cg-pro-api-key; Demo keys only work on the public host with
    x-cg-demo-api-key — and CoinGecko issues both in the same format,
    so the key alone cannot tell them apart. When the host is pinned
    via COINGECKO_API_BASE there is exactly one route; otherwise try
    the pro route first and fall back to the public route on 401/403.
    """
    if not CG_KEY:
        return [(CG_BASE, None)]
    if CG_BASE_EXPLICIT:
        header = "x-cg-pro-api-key" if "pro-api.coingecko.com" in CG_BASE else "x-cg-demo-api-key"
        return [(CG_BASE, header)]
    return [
        ("https://pro-api.coingecko.com/api/v3", "x-cg-pro-api-key"),
        ("https://api.coingecko.com/api/v3", "x-cg-demo-api-key"),
    ]


def cg_get(path: str):
    global CG_ROUTE
    routes = [CG_ROUTE] if CG_ROUTE else _cg_routes()
    last_err = None
    for base, header in routes:
        headers = {header: CG_KEY} if header else {}
        try:
            result = http_get_json(base + path, headers=headers)
        except urllib.error.HTTPError as e:
            # Wrong key type for this host (e.g. an Analyst key sent as a
            # demo key): try the other route instead of failing outright.
            if e.code in (401, 403) and CG_ROUTE is None and len(routes) > 1:
                last_err = e
                continue
            raise
        CG_ROUTE = (base, header)
        return result
    raise last_err  # pragma: no cover


def fmt_usd(x, digits=2):
    if x is None:
        return "n/a"
    if abs(x) >= 1_000_000:
        return f"${x/1_000_000:,.1f}M"
    if abs(x) >= 1:
        return f"${x:,.{digits}f}"
    return f"${x:.4f}"


def fmt_pct(x):
    return "n/a" if x is None else f"{x:+.1f}%"


# --------------------------------------------------------------------- data

def fetch_market_rows() -> list[dict]:
    return cg_get(
        "/coins/markets?vs_currency=usd&category=solana-ecosystem"
        "&order=market_cap_desc&per_page=250&page=1&sparkline=false"
        "&price_change_percentage=24h,7d"
    )


def fetch_pools(kind: str) -> list[dict]:
    data = http_get_json(f"{GT_BASE}/networks/solana/{kind}_pools?page=1", retries=2)
    return data.get("data") or []


def fetch_sol_daily_volumes() -> dict[str, float]:
    """SOL 24h volume sampled once per UTC day over the last 7 days.

    CoinGecko /coins/solana/market_chart total_volumes are rolling 24h
    volumes; taking the last sample of each day gives a clean daily series
    for a 7-day volume-trend read.
    """
    data = cg_get("/coins/solana/market_chart?vs_currency=usd&days=7")
    by_day: dict[str, float] = {}
    for ts, vol in data.get("total_volumes") or []:
        day = datetime.fromtimestamp(ts / 1000, timezone.utc).strftime("%Y-%m-%d")
        if vol:
            by_day[day] = float(vol)
    return by_day


# ------------------------------------------------------------------ report

def build() -> tuple[str, str, dict]:
    fetched = now_iso()
    stats = {"sources_ok": [], "sources_failed": []}

    rows: list[dict] = []
    try:
        rows = fetch_market_rows()
        stats["sources_ok"].append("CoinGecko /coins/markets (solana-ecosystem)")
    except Exception:
        stats["sources_failed"].append("CoinGecko /coins/markets")
    time.sleep(3)

    new_pools: list[dict] = []
    try:
        new_pools = fetch_pools("new")
        stats["sources_ok"].append("GeckoTerminal new pools")
    except Exception:
        stats["sources_failed"].append("GeckoTerminal new pools")
    time.sleep(3)

    trending_pools: list[dict] = []
    try:
        trending_pools = fetch_pools("trending")
        stats["sources_ok"].append("GeckoTerminal trending pools")
    except Exception:
        stats["sources_failed"].append("GeckoTerminal trending pools")
    time.sleep(3)

    sol_volumes: dict[str, float] = {}
    try:
        sol_volumes = fetch_sol_daily_volumes()
        stats["sources_ok"].append("CoinGecko /coins/solana/market_chart (7d volumes)")
    except Exception:
        stats["sources_failed"].append("CoinGecko /coins/solana/market_chart")

    sol = next((r for r in rows if r.get("id") == "solana"), None)
    tail = [r for r in rows[25:] if (r.get("total_volume") or 0) >= MIN_VOLUME]
    gainers = sorted(tail, key=lambda r: r.get("price_change_percentage_24h") or -1e9, reverse=True)[:10]
    losers = sorted(tail, key=lambda r: r.get("price_change_percentage_24h") or 1e9)[:10]
    gainers7 = sorted(tail, key=lambda r: r.get("price_change_percentage_7d_in_currency") or -1e9, reverse=True)[:10]
    losers7 = sorted(tail, key=lambda r: r.get("price_change_percentage_7d_in_currency") or 1e9)[:10]
    vol_days = sorted(sol_volumes)
    vol_trend_pct = None
    if len(vol_days) >= 4:
        half = len(vol_days) // 2
        first = sum(sol_volumes[d] for d in vol_days[:half]) / half
        second = sum(sol_volumes[d] for d in vol_days[half:]) / (len(vol_days) - half)
        if first:
            vol_trend_pct = (second / first - 1) * 100
    anomalies = sorted(
        tail,
        key=lambda r: (r.get("total_volume") or 0) / (r.get("market_cap") or 1),
        reverse=True,
    )[:10]

    # ---------------- Markdown ----------------
    md = [f"# Solana Long-Tail Daily — {today()}", ""]
    md.append(f"_Generated {fetched}. Long tail = Solana-ecosystem coins ranked #26+ by market cap "
              f"with ≥ ${MIN_VOLUME:,} 24h volume (n={len(tail)})._")
    md.append("")
    if sol:
        md.append(f"**Market context:** SOL {fmt_usd(sol.get('current_price'))} "
                  f"({fmt_pct(sol.get('price_change_percentage_24h'))} 24h, CoinGecko, {fetched}).")
        md.append("")
    md.append("## Top gainers (long tail, 24h)")
    for r in gainers:
        md.append(f"- **{r['name']} ({r['symbol'].upper()})** {fmt_pct(r.get('price_change_percentage_24h'))} "
                  f"— price {fmt_usd(r.get('current_price'))}, mcap {fmt_usd(r.get('market_cap'), 0)}, "
                  f"vol {fmt_usd(r.get('total_volume'), 0)}")
    md.append("")
    md.append("## Top losers (long tail, 24h)")
    for r in losers:
        md.append(f"- **{r['name']} ({r['symbol'].upper()})** {fmt_pct(r.get('price_change_percentage_24h'))} "
                  f"— price {fmt_usd(r.get('current_price'))}, mcap {fmt_usd(r.get('market_cap'), 0)}, "
                  f"vol {fmt_usd(r.get('total_volume'), 0)}")
    md.append("")
    md.append("## Top gainers (long tail, 7d)")
    for r in gainers7:
        md.append(f"- **{r['name']} ({r['symbol'].upper()})** {fmt_pct(r.get('price_change_percentage_7d_in_currency'))} "
                  f"— price {fmt_usd(r.get('current_price'))}, mcap {fmt_usd(r.get('market_cap'), 0)}, "
                  f"vol {fmt_usd(r.get('total_volume'), 0)}")
    md.append("")
    md.append("## Top losers (long tail, 7d)")
    for r in losers7:
        md.append(f"- **{r['name']} ({r['symbol'].upper()})** {fmt_pct(r.get('price_change_percentage_7d_in_currency'))} "
                  f"— price {fmt_usd(r.get('current_price'))}, mcap {fmt_usd(r.get('market_cap'), 0)}, "
                  f"vol {fmt_usd(r.get('total_volume'), 0)}")
    md.append("")
    md.append("## 7-day volume trend (SOL, CoinGecko market_chart)")
    if vol_days:
        series = ", ".join(f"{d[5:]}: {fmt_usd(sol_volumes[d], 0)}" for d in vol_days)
        md.append(f"- SOL 24h volume by day: {series} (CoinGecko /coins/solana/market_chart, {fetched})")
        if vol_trend_pct is not None:
            md.append(f"- Trend: second half of the week averaged **{vol_trend_pct:+.1f}%** vs the first half.")
    else:
        md.append("- (unavailable this run)")
    md.append("")
    md.append("## Volume anomalies (24h volume / market cap)")
    for r in anomalies:
        ratio = (r.get("total_volume") or 0) / (r.get("market_cap") or 1)
        md.append(f"- **{r['name']} ({r['symbol'].upper()})** turnover {ratio:.2f}× "
                  f"— vol {fmt_usd(r.get('total_volume'), 0)} vs mcap {fmt_usd(r.get('market_cap'), 0)}")
    md.append("")
    md.append("## New Solana DEX pools (GeckoTerminal)")
    for p in new_pools[:10]:
        a = p.get("attributes") or {}
        md.append(f"- **{a.get('name', '?')}** — liquidity {fmt_usd(float(a.get('reserve_in_usd') or 0), 0)}, "
                  f"created {a.get('pool_created_at', 'n/a')}")
    if not new_pools:
        md.append("- (unavailable this run)")
    md.append("")
    md.append("## Trending Solana pools (GeckoTerminal)")
    for p in trending_pools[:10]:
        a = p.get("attributes") or {}
        vol = (a.get("volume_usd") or {}).get("h24")
        md.append(f"- **{a.get('name', '?')}** — 24h volume {fmt_usd(float(vol), 0) if vol else 'n/a'}, "
                  f"liquidity {fmt_usd(float(a.get('reserve_in_usd') or 0), 0)}")
    if not trending_pools:
        md.append("- (unavailable this run)")
    md.append("")
    md.append(f"_Sources OK: {', '.join(stats['sources_ok']) or 'none'}"
              + (f". Failed: {', '.join(stats['sources_failed'])}." if stats["sources_failed"] else ".")
              + " Data powered by CoinGecko API and GeckoTerminal._")
    md_text = "\n".join(md) + "\n"

    # ---------------- HTML ----------------
    def table(headers, body_rows):
        th = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
        trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in body_rows)
        return f"<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>"

    def mover_rows(data, field="price_change_percentage_24h"):
        out = []
        for r in data:
            pct = r.get(field) or 0
            cls = "pos" if pct >= 0 else "neg"
            bar_w = min(abs(pct), 100)
            out.append([
                f"<b>{html.escape(r['name'])}</b> ({html.escape(r['symbol'].upper())})",
                f'<span class="{cls}">{fmt_pct(pct)}</span>',
                fmt_usd(r.get("current_price")),
                fmt_usd(r.get("market_cap"), 0),
                fmt_usd(r.get("total_volume"), 0),
                f'<div class="bar {cls}"><i style="width:{bar_w:.0f}%"></i></div>',
            ])
        return out

    vol_rows_html = [[d, fmt_usd(sol_volumes[d], 0)] for d in vol_days]
    vol_trend_line = ""
    if vol_trend_pct is not None:
        vol_trend_line = (f"<p class='ctx'>Second half of the week averaged "
                          f"<b>{vol_trend_pct:+.1f}%</b> vs the first half.</p>")

    sol_line = ""
    if sol:
        sol_line = (f"<p class='ctx'>SOL {fmt_usd(sol.get('current_price'))} "
                    f"({fmt_pct(sol.get('price_change_percentage_24h'))} 24h)</p>")
    pool_rows_html = []
    for p in new_pools[:10]:
        a = p.get("attributes") or {}
        pool_rows_html.append([
            f"<b>{html.escape(str(a.get('name', '?')))}</b>",
            fmt_usd(float(a.get("reserve_in_usd") or 0), 0),
            html.escape(str(a.get("pool_created_at", "n/a"))),
        ])
    trend_rows_html = []
    for p in trending_pools[:10]:
        a = p.get("attributes") or {}
        vol = (a.get("volume_usd") or {}).get("h24")
        trend_rows_html.append([
            f"<b>{html.escape(str(a.get('name', '?')))}</b>",
            fmt_usd(float(vol), 0) if vol else "n/a",
            fmt_usd(float(a.get("reserve_in_usd") or 0), 0),
        ])
    anomaly_rows = []
    for r in anomalies:
        ratio = (r.get("total_volume") or 0) / (r.get("market_cap") or 1)
        anomaly_rows.append([
            f"<b>{html.escape(r['name'])}</b> ({html.escape(r['symbol'].upper())})",
            f"{ratio:.2f}×",
            fmt_usd(r.get("total_volume"), 0),
            fmt_usd(r.get("market_cap"), 0),
        ])

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solana Long-Tail Daily — {today()}</title>
<style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:2rem auto;max-width:960px;padding:0 1rem;color:#14201c;background:#f7f9f7}}
h1{{font-size:1.6rem;margin-bottom:.2rem}} h2{{margin-top:2rem;font-size:1.15rem}}
.ctx,.sub{{color:#5a6b63}} table{{border-collapse:collapse;width:100%;background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
th,td{{text-align:left;padding:.45rem .6rem;border-bottom:1px solid #e6ece8;font-size:.92rem}}
th{{background:#0e3b2e;color:#fff}} .pos{{color:#0a7d43}} .neg{{color:#c22f2f}}
.bar{{background:#edf1ee;border-radius:4px;height:8px;width:110px}} .bar i{{display:block;height:8px;border-radius:4px}}
.bar.pos i{{background:#0a7d43}} .bar.neg i{{background:#c22f2f}}
footer{{margin-top:2.5rem;color:#5a6b63;font-size:.85rem}}
</style></head><body>
<h1>🌴 Solana Long-Tail Daily</h1>
<p class="sub">{today()} · generated {fetched} · long tail = Solana-ecosystem coins ranked #26+ by market cap with ≥ ${MIN_VOLUME:,} 24h volume (n={len(tail)})</p>
<p class="sub">Data powered by CoinGecko API and GeckoTerminal (CoinGecko's on-chain data product).</p>
{sol_line}
<h2>🚀 Top gainers (24h)</h2>
{table(["Token", "24h", "Price", "Market cap", "24h volume", ""], mover_rows(gainers))}
<h2>🩸 Top losers (24h)</h2>
{table(["Token", "24h", "Price", "Market cap", "24h volume", ""], mover_rows(losers))}
<h2>📅 Top gainers (7d)</h2>
{table(["Token", "7d", "Price", "Market cap", "24h volume", ""], mover_rows(gainers7, "price_change_percentage_7d_in_currency"))}
<h2>📉 Top losers (7d)</h2>
{table(["Token", "7d", "Price", "Market cap", "24h volume", ""], mover_rows(losers7, "price_change_percentage_7d_in_currency"))}
<h2>🌊 7-day volume trend (SOL 24h volume by day)</h2>
{table(["Day (UTC)", "SOL 24h volume"], vol_rows_html) if vol_rows_html else "<p>(unavailable this run)</p>"}
{vol_trend_line}
<h2>🔥 Volume anomalies (volume / market cap)</h2>
{table(["Token", "Turnover", "24h volume", "Market cap"], anomaly_rows)}
<h2>🌱 New Solana DEX pools</h2>
{table(["Pool", "Liquidity", "Created"], pool_rows_html) if pool_rows_html else "<p>(unavailable this run)</p>"}
<h2>📈 Trending Solana pools</h2>
{table(["Pool", "24h volume", "Liquidity"], trend_rows_html) if trend_rows_html else "<p>(unavailable this run)</p>"}
<footer>Sources OK: {html.escape(', '.join(stats['sources_ok']) or 'none')}. Data powered by CoinGecko API and GeckoTerminal. Generated by longtail-daily — not investment advice.</footer>
</body></html>
"""
    return md_text, page, stats


def main() -> int:
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(outdir, exist_ok=True)
    md_text, page, stats = build()
    md_path = os.path.join(outdir, f"report-{today()}.md")
    html_path = os.path.join(outdir, "index.html")
    with open(md_path, "w") as f:
        f.write(md_text)
    with open(html_path, "w") as f:
        f.write(page)
    print(f"wrote {md_path} ({len(md_text)} chars)")
    print(f"wrote {html_path} ({len(page)} chars)")
    print("sources ok:", stats["sources_ok"], "| failed:", stats["sources_failed"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

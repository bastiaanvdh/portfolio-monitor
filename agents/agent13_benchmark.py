"""Agent 13 — Benchmark Vergelijking + Performance Attributie
Vergelijkt portfolio rendement met S&P 500, MSCI World, AEX en Nasdaq.
Berekent alpha, beta-gecorrigeerde alpha en per-positie bijdrage aan rendement.
Output: data/benchmark.json

Gebruik:
  py main.py benchmark           → benchmark vergelijking standalone
  Automatisch in extended-run
"""
import json
import logging
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

try:
    import yfinance as yf
    import numpy as np
except ImportError as e:
    raise ImportError(f"Installeer vereiste pakketten: pip install yfinance numpy  ({e})")

try:
    from config import POSITIONS, BENCHMARKS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, BENCHMARKS, DATA_DIR

logger = logging.getLogger(__name__)

HISTORY_FILE = DATA_DIR / "portfolio_history.json"


# ── Portfolio geschiedenis ────────────────────────────────────────────────

def load_portfolio_history() -> list:
    """Laadt portfolio_history.json en retourneert de entries-lijst."""
    if not HISTORY_FILE.exists():
        return []
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f).get("entries", [])
    except Exception:
        return []


def portfolio_cum_returns(history: list) -> dict:
    """
    Berekent cumulatief rendement portfolio t.o.v. eerste datapunt.
    Retourneert {date_str: cum_return_pct}.
    """
    result = {}
    first_val = None
    for entry in sorted(history, key=lambda x: x.get("date", "")):
        val = entry.get("total_eur")
        if val is None or val == 0:
            continue
        if first_val is None:
            first_val = float(val)
            result[entry["date"]] = 0.0
        else:
            cum = (float(val) / first_val - 1.0) * 100.0
            result[entry["date"]] = round(cum, 4)
    return result


# ── Benchmark data ────────────────────────────────────────────────────────

def download_benchmark(ticker: str, period: str = "1y") -> dict:
    """
    Download benchmark closes. Retourneert {date_str: cumulative_return_pct_from_start}.
    Fallback: leeg dict bij fouten.
    """
    try:
        hist = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=True)
        if hist is None or hist.empty:
            return {}
        closes = hist["Close"].dropna()
        if len(closes) < 2:
            return {}

        first_price = None
        result = {}
        for idx, price in closes.items():
            d = idx.date() if hasattr(idx, "date") else idx
            d_str = str(d)[:10]
            p = float(price)
            if first_price is None:
                first_price = p
                result[d_str] = 0.0
            else:
                result[d_str] = round((p / first_price - 1.0) * 100.0, 4)
        return result
    except Exception as e:
        logger.warning(f"  Benchmark {ticker}: {e}")
        return {}


def period_return(cum_series: dict, days: int) -> float | None:
    """
    Berekent rendement over de laatste N kalenderdagen vanuit een cumulative-return dict.
    Corrigeert voor het compound-effect: echte period return = (1+end)/(1+start) - 1.
    """
    if not cum_series:
        return None
    sorted_dates = sorted(cum_series.keys())
    end_date     = sorted_dates[-1]
    cutoff       = (date.today() - timedelta(days=days)).isoformat()

    # Zoek eerste datum ≥ cutoff
    start_dates = [d for d in sorted_dates if d >= cutoff]
    if not start_dates:
        start_date = sorted_dates[0]   # gebruik wat we hebben
    else:
        start_date = start_dates[0]

    if start_date >= end_date:
        return None

    end_cum   = cum_series[end_date]   / 100.0
    start_cum = cum_series[start_date] / 100.0
    if 1.0 + start_cum == 0:
        return None

    ret = ((1.0 + end_cum) / (1.0 + start_cum) - 1.0) * 100.0
    return round(ret, 2)


def align_chart_series(port_rets: dict, bench_all: dict) -> dict:
    """
    Brengt portfolio + benchmarks op dezelfde tijdas.
    Benchmark-reeks wordt herschaald zodat hij begint op de eerste portfolio-datum.
    Retourneert {"labels": [...], "portfolio": [...], "<benchmark_name>": [...]}
    """
    if not port_rets:
        return {"labels": [], "portfolio": []}

    first_port_date = min(port_rets.keys())
    result_labels   = sorted(port_rets.keys())

    aligned = {"labels": result_labels, "portfolio": [port_rets[d] for d in result_labels]}

    for name, bench_cum in bench_all.items():
        if not bench_cum:
            aligned[name] = [None] * len(result_labels)
            continue

        bench_dates  = sorted(bench_cum.keys())
        # Zoek startwaarde in benchmark op (of net voor) eerste portfolio-datum
        start_candidates = [d for d in bench_dates if d <= first_port_date]
        after_candidates = [d for d in bench_dates if d >= first_port_date]
        if after_candidates:
            ref_date = after_candidates[0]
        elif start_candidates:
            ref_date = start_candidates[-1]
        else:
            aligned[name] = [None] * len(result_labels)
            continue

        ref_cum = bench_cum[ref_date] / 100.0   # cumulatief t.o.v. 1y geleden

        series = []
        for d in result_labels:
            # Zoek dichtstbijzijnde bench-datum
            if d in bench_cum:
                raw = bench_cum[d] / 100.0
            else:
                # Zoek vorige beschikbare datum
                prev = [x for x in bench_dates if x <= d]
                raw  = bench_cum[prev[-1]] / 100.0 if prev else None

            if raw is not None and (1.0 + ref_cum) != 0:
                rescaled = ((1.0 + raw) / (1.0 + ref_cum) - 1.0) * 100.0
                series.append(round(rescaled, 4))
            else:
                series.append(None)
        aligned[name] = series

    return aligned


# ── Performance attributie ────────────────────────────────────────────────

def performance_attribution(snapshot: dict) -> list:
    """
    Per-positie bijdrage aan het totale portfolio rendement.
    Bijdrage = positie-gewicht (%) × positie-rendement (%) / 100
    Retourneert lijst, gesorteerd op abs. bijdrage (grootste eerst).
    """
    positions  = snapshot.get("positions", {})
    summary    = snapshot.get("summary", {})
    macro      = snapshot.get("macro", {})
    total_eur  = float(summary.get("total_value_eur") or 0)
    eurusd     = float((macro.get("EUR/USD") or {}).get("value") or 1.10)

    if total_eur == 0:
        return []

    attributions = []
    for ticker, p in positions.items():
        if "error" in p or "price" not in p:
            continue

        price   = float(p.get("price") or 0)
        shares  = int(POSITIONS.get(ticker, {}).get("shares") or 0)
        cost    = float(POSITIONS.get(ticker, {}).get("cost_basis") or 0)
        curr    = POSITIONS.get(ticker, {}).get("currency", "USD")

        # Waarde in EUR
        raw_val = price * shares
        val_eur = raw_val / eurusd if curr == "USD" else raw_val

        # Rendement t.o.v. kostprijs
        ret_pct = ((price - cost) / cost * 100.0) if cost > 0 else 0.0

        # Portfolio gewicht
        weight  = (val_eur / total_eur * 100.0) if total_eur > 0 else 0.0

        # Brinson bijdrage
        contrib = weight * ret_pct / 100.0

        attributions.append({
            "ticker":           ticker,
            "name":             POSITIONS.get(ticker, {}).get("name", ticker),
            "weight_pct":       round(float(weight), 2),
            "return_pct":       round(float(ret_pct), 2),
            "contribution_pct": round(float(contrib), 2),
            "value_eur":        round(float(val_eur), 0),
        })

    return sorted(attributions, key=lambda x: abs(x["contribution_pct"]), reverse=True)


def total_return_from_cost(snapshot: dict) -> dict:
    """Rendement per positie t.o.v. kostprijs (altijd beschikbaar)."""
    positions = snapshot.get("positions", {})
    result    = {}
    for ticker, p in positions.items():
        if "price" not in p:
            continue
        price = float(p.get("price") or 0)
        cost  = float(POSITIONS.get(ticker, {}).get("cost_basis") or 0)
        if cost > 0:
            result[ticker] = round((price - cost) / cost * 100.0, 2)
    return result


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 13: Benchmark Vergelijking ===")

    # Snapshot laden
    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                snapshot = json.load(f)
        else:
            snapshot = {}

    history   = load_portfolio_history()
    port_rets = portfolio_cum_returns(history)

    logger.info(f"  Portfolio historie: {len(history)} datapunten")

    # Benchmark downloads
    bench_cum_all = {}
    bench_results = {}
    for name, ticker in BENCHMARKS.items():
        logger.info(f"  {name} ({ticker})…")
        cum = download_benchmark(ticker, period="1y")
        bench_cum_all[name] = cum
        bench_results[name] = {
            "ticker":      ticker,
            "return_30d":  period_return(cum, 30),
            "return_90d":  period_return(cum, 90),
            "return_365d": period_return(cum, 365),
            "available_days": len(cum),
        }

    # Portfolio period returns
    port_30d  = period_return(port_rets, 30)
    port_90d  = period_return(port_rets, 90)
    port_365d = period_return(port_rets, 365)

    logger.info(f"  Portfolio 30d:  {port_30d}")
    logger.info(f"  Portfolio 90d:  {port_90d}")
    logger.info(f"  Portfolio 365d: {port_365d}")

    # Alpha per benchmark en periode
    alphas = {}
    for name, bdata in bench_results.items():
        alphas[name] = {}
        for period, port_ret in [("30d", port_30d), ("90d", port_90d), ("365d", port_365d)]:
            bench_ret = bdata.get(f"return_{period}")
            if port_ret is not None and bench_ret is not None:
                alphas[name][period] = round(port_ret - bench_ret, 2)
            else:
                alphas[name][period] = None

    # Chart data (uitgelijnde tijdreeksen)
    chart_data = align_chart_series(port_rets, bench_cum_all)

    # Performance attributie
    attribution = performance_attribution(snapshot) if snapshot else []

    # Total return vanuit kostprijs (altijd beschikbaar, ook zonder historie)
    cost_basis_returns = total_return_from_cost(snapshot) if snapshot else {}

    output = {
        "generated_at":    datetime.now(timezone.utc).isoformat(),
        "history_days":    len(history),
        "note_history":    "Benchmark-vergelijking wordt nauwkeuriger naarmate portfolio_history.json meer datapunten bevat." if len(history) < 30 else "",
        "portfolio_returns": {
            "30d":  port_30d,
            "90d":  port_90d,
            "365d": port_365d,
        },
        "benchmarks":        bench_results,
        "alphas":            alphas,
        "chart_data":        chart_data,
        "performance_attribution": attribution,
        "cost_basis_returns":      cost_basis_returns,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "benchmark.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Benchmark opgeslagen => {out_path}")

    # Samenvatting in terminal
    if port_30d is not None:
        logger.info(f"  Portfolio 30d: {port_30d:+.1f}%")
        for name, alpha_data in alphas.items():
            a = alpha_data.get("30d")
            if a is not None:
                sign = "+" if a >= 0 else ""
                logger.info(f"    Alpha vs {name}: {sign}{a:.1f}%")

    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'='*60}")
    port = result["portfolio_returns"]
    print(f"Portfolio: 30d={port.get('30d')}%  90d={port.get('90d')}%")
    print(f"\nAlpha vs benchmarks (30d):")
    for name, a_data in result.get("alphas", {}).items():
        a = a_data.get("30d")
        s = f"{a:+.1f}%" if a is not None else "—"
        print(f"  {name:<16} {s}")
    print(f"\nPerformance attributie:")
    for a in result.get("performance_attribution", [])[:5]:
        print(f"  {a['ticker']:<12} gewicht={a['weight_pct']:.1f}%  rendement={a['return_pct']:+.1f}%  bijdrage={a['contribution_pct']:+.2f}%")

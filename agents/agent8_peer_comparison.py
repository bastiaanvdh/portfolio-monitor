"""Agent 8 — Peer Vergelijking
Vergelijkt elke portfoliopositie met 2–3 sectorgenoten op sleutelmetrics.
Output: data/peer_comparison.json
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import POSITIONS, PEER_MAP, PEER_METRICS, PEER_METRIC_WEIGHTS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, PEER_MAP, PEER_METRICS, PEER_METRIC_WEIGHTS, DATA_DIR

logger = logging.getLogger(__name__)


# ── Data ophalen ──────────────────────────────────────────────────────────

def fetch_ticker_metrics(ticker: str) -> dict:
    import yfinance as yf
    info = yf.Ticker(ticker).info or {}

    result = {}
    for metric_key, (yf_key, label, direction) in PEER_METRICS.items():
        raw = info.get(yf_key)
        val = None
        if raw is not None:
            try:
                val = float(raw)
                # Percentages: grossMargins etc. komen als fractie (0.74 = 74%)
                if yf_key in ("grossMargins", "operatingMargins", "netMargins",
                              "returnOnEquity", "returnOnAssets", "revenueGrowth",
                              "earningsGrowth"):
                    val = round(val * 100, 1)
                else:
                    val = round(val, 2)
            except (TypeError, ValueError):
                val = None
        result[metric_key] = val
    return result


def fetch_all_metrics(portfolio_ticker: str) -> dict[str, dict]:
    """Haalt metrics op voor portfolioaandeel + alle peers."""
    peers   = PEER_MAP.get(portfolio_ticker, [])
    all_tkr = [portfolio_ticker] + peers
    data    = {}
    for tkr in all_tkr:
        logger.info(f"    {tkr}…")
        try:
            data[tkr] = fetch_ticker_metrics(tkr)
        except Exception as e:
            logger.warning(f"    {tkr}: FAILED — {e}")
            data[tkr] = {}
    return data


# ── Ranking & scoring ─────────────────────────────────────────────────────

def rank_metric(portfolio_ticker: str, metric: str, all_data: dict,
                direction: str) -> dict:
    """Rankt portfolio-aandeel t.o.v. peers op één metric."""
    tickers_with_data = {
        tkr: all_data[tkr][metric]
        for tkr in all_data
        if all_data[tkr].get(metric) is not None
    }
    if len(tickers_with_data) < 2:
        return {"rank": None, "of": len(all_data), "percentile": None}

    sorted_tickers = sorted(
        tickers_with_data,
        key=lambda t: tickers_with_data[t],
        reverse=(direction == "hoger"),
    )
    rank = sorted_tickers.index(portfolio_ticker) + 1 if portfolio_ticker in sorted_tickers else None
    total = len(sorted_tickers)
    percentile = round((total - rank) / (total - 1) * 100) if rank and total > 1 else None

    return {"rank": rank, "of": total, "percentile": percentile}


def compute_peer_score(portfolio_ticker: str, all_data: dict) -> dict:
    """Gewogen peer score 0–100 op basis van ranking per metric."""
    total_weight  = 0
    scored_weight = 0
    check_details = []

    for metric_key, (yf_key, label, direction) in PEER_METRICS.items():
        weight   = PEER_METRIC_WEIGHTS.get(metric_key, 1)
        own_val  = all_data.get(portfolio_ticker, {}).get(metric_key)
        ranking  = rank_metric(portfolio_ticker, metric_key, all_data, direction)
        percentile = ranking.get("percentile")

        # Peer-waarden voor vergelijking
        peer_vals = {
            tkr: all_data[tkr].get(metric_key)
            for tkr in all_data if tkr != portfolio_ticker
        }

        status = "onbekend"
        if percentile is not None:
            total_weight  += weight
            scored_weight += weight * percentile / 100
            if percentile >= 60:
                status = "beter"
            elif percentile >= 40:
                status = "vergelijkbaar"
            else:
                status = "slechter"

        check_details.append({
            "metric":     metric_key,
            "label":      label,
            "direction":  direction,
            "own_value":  own_val,
            "peer_values": peer_vals,
            "rank":       ranking.get("rank"),
            "of":         ranking.get("of"),
            "percentile": percentile,
            "status":     status,
            "weight":     weight,
        })

    score = round(scored_weight / total_weight * 100) if total_weight > 0 else None

    if score is None:     verdict = "Geen data"
    elif score >= 70:     verdict = "Sterkste naam in categorie"
    elif score >= 50:     verdict = "Bovengemiddeld"
    elif score >= 40:     verdict = "Middenmoter"
    else:                 verdict = "Relatief zwak — heroverwegen"

    return {"score": score, "verdict": verdict, "checks": check_details}


# ── Main ──────────────────────────────────────────────────────────────────

def run() -> dict:
    logger.info("=== Agent 8: Peer Vergelijking ===")

    results = {}
    for ticker in POSITIONS:
        peers = PEER_MAP.get(ticker, [])
        logger.info(f"  {ticker} vs {peers}…")

        all_data = fetch_all_metrics(ticker)
        scoring  = compute_peer_score(ticker, all_data)

        results[ticker] = {
            "name":    POSITIONS[ticker]["name"],
            "peers":   peers,
            "metrics": all_data,
            "scoring": scoring,
        }
        logger.info(f"    Peer Score: {scoring['score']}/100 — {scoring['verdict']}")

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "comparisons":  results,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "peer_comparison.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False,
                  default=lambda o: None)   # numpy None-safe

    logger.info(f"Peer vergelijking opgeslagen -> {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'Ticker':<12} {'Score':>6}  {'Bar':<12}  Verdict")
    print("-" * 55)
    for ticker, data in result["comparisons"].items():
        s  = data["scoring"]
        sc = s.get("score") or 0
        bar = "#" * round(sc / 10) + "." * (10 - round(sc / 10))
        print(f"{ticker:<12} {sc:>5}%  [{bar}]  {s.get('verdict','')}")

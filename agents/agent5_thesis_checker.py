"""Agent 5 — Thesis Thermometer
Haalt fundamentele data op per positie via yfinance en toetst aan exitregels.
Output: data/thesis_scores.json + visueel overzicht in de dagbriefing.
"""
import json
import logging
import operator
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import POSITIONS, THESIS_RULES, PRICE_TARGETS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, THESIS_RULES, PRICE_TARGETS, DATA_DIR

logger = logging.getLogger(__name__)

OPS = {
    ">=": operator.ge,
    "<=": operator.le,
    ">":  operator.gt,
    "<":  operator.lt,
    "==": operator.eq,
}

# ── Fundamentals ophalen ──────────────────────────────────────────────────

def fetch_fundamentals(ticker: str) -> dict:
    """Haalt alle benodigde fundamentele metrics op via yfinance."""
    import yfinance as yf

    t    = yf.Ticker(ticker)
    info = t.info or {}

    # Omzetgroei: vergelijk TTM met vorig jaar via financials
    revenue_growth = None
    try:
        fin = t.financials  # kolommen = kwartalen, rijen = metrics
        if fin is not None and not fin.empty and "Total Revenue" in fin.index:
            rev = fin.loc["Total Revenue"].dropna()
            if len(rev) >= 2:
                newest = float(rev.iloc[0])
                oldest = float(rev.iloc[-1])
                if oldest != 0:
                    revenue_growth = round((newest - oldest) / abs(oldest) * 100, 1)
    except Exception:
        pass

    # Nettomarge uit info of berekend
    net_margin = None
    if info.get("profitMargins"):
        net_margin = round(float(info["profitMargins"]) * 100, 1)

    gross_margin = None
    if info.get("grossMargins"):
        gross_margin = round(float(info["grossMargins"]) * 100, 1)

    op_margin = None
    if info.get("operatingMargins"):
        op_margin = round(float(info["operatingMargins"]) * 100, 1)

    return {
        "gross_margin_pct":   gross_margin,
        "net_margin":         net_margin,
        "operating_margin":   op_margin,
        "revenue_growth_pct": revenue_growth or (round(float(info["revenueGrowth"]) * 100, 1) if info.get("revenueGrowth") else None),
        "pe_ratio":           round(float(info["trailingPE"]), 1) if info.get("trailingPE") else None,
        "forward_pe":         round(float(info["forwardPE"]), 1)  if info.get("forwardPE")  else None,
        "return_on_equity":   round(float(info["returnOnEquity"]) * 100, 1) if info.get("returnOnEquity") else None,
        "return_on_assets":   round(float(info["returnOnAssets"]) * 100, 1) if info.get("returnOnAssets") else None,
        "current_ratio":      round(float(info["currentRatio"]), 2) if info.get("currentRatio") else None,
        "debt_to_equity":     round(float(info["debtToEquity"]), 1) if info.get("debtToEquity") else None,
        "dividend_yield":     round(float(info["dividendYield"]) * 100, 2) if info.get("dividendYield") else None,
        "market_cap":         info.get("marketCap"),
        "eps_ttm":            info.get("trailingEps"),
        "revenue_ttm":        info.get("totalRevenue"),
        "free_cashflow":      info.get("freeCashflow"),
        "52w_high":           info.get("fiftyTwoWeekHigh"),
        "52w_low":            info.get("fiftyTwoWeekLow"),
    }


# ── Thesis scoring ────────────────────────────────────────────────────────

def score_ticker(ticker: str, fundamentals: dict) -> dict:
    """Toetst fundamentals aan thesis-regels. Geeft score 0-100 + per-check details."""
    rules = THESIS_RULES.get(ticker, [])
    if not rules:
        return {"score": None, "checks": [], "verdict": "geen regels"}

    checks       = []
    total_weight = 0
    passed_weight = 0

    for rule in rules:
        metric    = rule["metric"]
        threshold = rule["threshold"]
        op_str    = rule["op"]
        label     = rule["label"]
        weight    = rule["weight"]
        value     = fundamentals.get(metric)

        total_weight += weight

        if value is None:
            status = "onbekend"
            passed = None
        else:
            passed = OPS[op_str](value, threshold)
            status = "groen" if passed else "rood"
            if passed:
                passed_weight += weight

        checks.append({
            "label":     label,
            "metric":    metric,
            "value":     value,
            "threshold": threshold,
            "op":        op_str,
            "weight":    weight,
            "status":    status,
        })

    # Score = gewogen percentage van geslaagde checks (onbekend = neutraal = 50% weight)
    unknown_checks = [c for c in checks if c["status"] == "onbekend"]
    known_weight   = total_weight - sum(c["weight"] for c in unknown_checks)
    if known_weight == 0:
        score = 50
    else:
        score = round(passed_weight / known_weight * 100)

    if score >= 75:
        verdict = "thesis intact"
    elif score >= 50:
        verdict = "lichte zorgen"
    elif score >= 25:
        verdict = "thesis onder druk"
    else:
        verdict = "thesis-breuk risico"

    return {
        "score":   score,
        "checks":  checks,
        "verdict": verdict,
        "passed":  passed_weight,
        "total":   known_weight,
    }


# ── Upside berekening ─────────────────────────────────────────────────────

def calc_upside(ticker: str, current_price: float) -> dict:
    targets = PRICE_TARGETS.get(ticker, {})
    if not targets or not current_price:
        return {}
    result = {}
    for scenario, target in targets.items():
        if target and current_price:
            result[scenario] = {
                "target": target,
                "upside_pct": round((target - current_price) / current_price * 100, 1),
            }
    return result


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 5: Thesis Thermometer ===")

    # Laad snapshot voor huidige koersen
    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                snapshot = json.load(f)

    positions_data = snapshot.get("positions", {}) if snapshot else {}

    results = {}
    for ticker in POSITIONS:
        logger.info(f"  {ticker}: fundamentals ophalen…")
        try:
            fundamentals = fetch_fundamentals(ticker)
            scoring      = score_ticker(ticker, fundamentals)
            current_price = positions_data.get(ticker, {}).get("price")
            upside       = calc_upside(ticker, current_price) if current_price else {}

            results[ticker] = {
                "name":         POSITIONS[ticker]["name"],
                "fundamentals": fundamentals,
                "scoring":      scoring,
                "upside":       upside,
            }
            logger.info(f"    Score: {scoring['score']}/100 — {scoring['verdict']}")

        except Exception as e:
            logger.warning(f"    {ticker}: FAILED — {e}")
            results[ticker] = {"name": POSITIONS[ticker]["name"], "error": str(e)}

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scores":       results,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "thesis_scores.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Thesis scores opgeslagen → {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'='*55}")
    print(f"{'Ticker':<12} {'Score':>6}  {'Verdict'}")
    print(f"{'─'*55}")
    for ticker, data in result["scores"].items():
        if "error" in data:
            print(f"{ticker:<12} {'ERROR':>6}  {data['error'][:35]}")
        else:
            s = data["scoring"]
            bar_filled = round(s["score"] / 10)
            bar = "█" * bar_filled + "░" * (10 - bar_filled)
            print(f"{ticker:<12} {s['score']:>5}%  {bar}  {s['verdict']}")

"""Agent 9 — Reële Waardeschatting
Berekent een model-gebaseerde fair value per positie via twee methoden.
Output: data/valuation.json
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import POSITIONS, SECTOR_PE, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, SECTOR_PE, DATA_DIR

logger = logging.getLogger(__name__)

MARGIN_ZONES = [
    (+20,  float("inf"),  "Aantrekkelijk geprijsd",       "#0d1f35", "#378ADD"),
    (+5,   +20,           "Redelijk geprijsd",             "#1a2535", "#85B7EB"),
    (-5,   +5,            "Rond fair value",               "#1e2028", "#D3D1C7"),
    (-20,  -5,            "Licht duur",                    "#2d2208", "#FAC775"),
    (float("-inf"), -20,  "Significant overgewaardeerd",   "#2d0f0f", "#F7C1C1"),
]

def _zone(margin_pct: float) -> tuple[str, str, str]:
    for low, high, label, bg, col in MARGIN_ZONES:
        if low <= margin_pct < high:
            return label, bg, col
    return "Onbekend", "#1e2028", "#888"


# ── Data ophalen ──────────────────────────────────────────────────────────

def fetch_valuation_inputs(ticker: str) -> dict:
    import yfinance as yf
    info = yf.Ticker(ticker).info or {}

    def _f(key):
        v = info.get(key)
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    trailing_eps    = _f("trailingEps")
    forward_eps     = _f("forwardEps")
    revenue_growth  = _f("revenueGrowth")   # fractie, bijv. 0.12 = 12%
    earnings_growth = _f("earningsGrowth")  # fractie
    trailing_pe     = _f("trailingPE")
    forward_pe      = _f("forwardPE")

    # ── Analist consensus ────────────────────────────────────────────────────
    analyst_target_mean = _f("targetMeanPrice")
    analyst_target_high = _f("targetHighPrice")
    analyst_target_low  = _f("targetLowPrice")
    analyst_count       = info.get("numberOfAnalystOpinions")
    rec_key             = (info.get("recommendationKey") or "").lower().replace("_", " ")
    # Normaliseer recommendation naar leesbaar label
    rec_map = {
        "strong buy":  ("Strong Buy",  "#378ADD"),
        "buy":         ("Buy",         "#85B7EB"),
        "hold":        ("Hold",        "#D3D1C7"),
        "underperform":("Underperform","#FAC775"),
        "sell":        ("Sell",        "#F7C1C1"),
        "strong sell": ("Strong Sell", "#F7C1C1"),
    }
    rec_label, rec_color = rec_map.get(rec_key, (rec_key.title() if rec_key else "Geen data", "#888888"))

    # Afleiden van missende forward EPS
    if forward_eps is None and trailing_eps and revenue_growth:
        forward_eps = trailing_eps * (1 + revenue_growth)

    # EPS groei in % voor PEG model
    eps_growth_pct = None
    if earnings_growth is not None:
        eps_growth_pct = earnings_growth * 100
    elif revenue_growth is not None:
        eps_growth_pct = revenue_growth * 100  # conservatieve proxy

    return {
        "trailing_eps":    trailing_eps,
        "forward_eps":     forward_eps,
        "revenue_growth":  revenue_growth,
        "eps_growth_pct":  eps_growth_pct,
        "trailing_pe":     trailing_pe,
        "forward_pe":      forward_pe,
        "analyst_target_mean": analyst_target_mean,
        "analyst_target_high": analyst_target_high,
        "analyst_target_low":  analyst_target_low,
        "analyst_count":       int(analyst_count) if analyst_count is not None else None,
        "analyst_recommendation": rec_label,
        "analyst_rec_color":      rec_color,
    }


# ── Model A: Forward EPS × Sector P/E ────────────────────────────────────

def model_a(inputs: dict, sector_pe: float) -> float | None:
    fwd = inputs.get("forward_eps")
    if fwd is None or fwd <= 0:
        return None
    return round(fwd * sector_pe, 2)


# ── Model B: PEG-1 (Lynch/Graham) ────────────────────────────────────────

def model_b(inputs: dict) -> float | None:
    eps    = inputs.get("trailing_eps")
    growth = inputs.get("eps_growth_pct")
    if eps is None or eps <= 0 or growth is None:
        return None
    intrinsic_pe = min(max(growth, 5), 40)   # cap: 5–40
    return round(eps * intrinsic_pe, 2)


# ── Fair value + margin of safety ────────────────────────────────────────

def compute_fair_value(ticker: str, current_price: float) -> dict:
    sector_pe = SECTOR_PE.get(ticker, 25)
    inputs    = fetch_valuation_inputs(ticker)

    val_a = model_a(inputs, sector_pe)
    val_b = model_b(inputs)

    # Gewogen gemiddelde
    if val_a is not None and val_b is not None:
        fair_value = round(0.6 * val_a + 0.4 * val_b, 2)
        method     = "Model A (60%) + PEG (40%)"
    elif val_a is not None:
        fair_value = val_a
        method     = "Model A alleen (forward EPS × sector P/E)"
    elif val_b is not None:
        fair_value = val_b
        method     = "PEG-1 alleen (trailing EPS × groei)"
    else:
        return {
            "ticker": ticker, "current_price": current_price,
            "fair_value": None, "model_a": None, "model_b": None,
            "margin_of_safety": None, "zone": "Geen data",
            "method": "Onvoldoende EPS-data", "inputs": inputs,
        }

    margin = round((fair_value - current_price) / fair_value * 100, 1)
    zone_label, zone_bg, zone_col = _zone(margin)

    # ── Implied growth (PEG=1 methode) ───────────────────────────────────
    # Onder PEG=1: P/E ≈ EPS-groei%. Dus forward P/E = door markt ingeprijsde groei.
    # Formule: current_forward_pe = current_price / forward_eps
    # Implied growth = current_forward_pe  (in %)
    # Sector baseline = SECTOR_PE (als proxy voor "redelijke" verwachte groei)
    # Growth premium = implied_growth - sector_pe  (extra groei die markt verdisconteert)
    fwd_eps = inputs.get("forward_eps")
    implied_growth       = None
    growth_premium       = None
    implied_growth_label = None

    if fwd_eps and fwd_eps > 0:
        current_fwd_pe = current_price / fwd_eps
        implied_growth = round(float(current_fwd_pe), 1)
        growth_premium = round(float(current_fwd_pe - sector_pe), 1)

        if growth_premium > 15:
            implied_growth_label = f"Markt prijst ~{implied_growth:.0f}% EPS-groei in — {growth_premium:.0f}% boven sectorgemiddelde. Hoge lat."
        elif growth_premium > 5:
            implied_growth_label = f"Markt prijst ~{implied_growth:.0f}% EPS-groei in — licht boven sectorgemiddelde ({sector_pe}%)."
        elif growth_premium >= -5:
            implied_growth_label = f"Markt prijst ~{implied_growth:.0f}% EPS-groei in — in lijn met sectorgemiddelde ({sector_pe}%)."
        else:
            implied_growth_label = f"Markt prijst ~{implied_growth:.0f}% EPS-groei in — ONDER sectorgemiddelde. Mogelijk conservatief gewaardeerd."

    return {
        "ticker":            ticker,
        "current_price":     current_price,
        "fair_value":        fair_value,
        "model_a":           val_a,
        "model_b":           val_b,
        "margin_of_safety":  margin,
        "zone":              zone_label,
        "zone_bg":           zone_bg,
        "zone_color":        zone_col,
        "method":            method,
        "sector_pe_used":    sector_pe,
        "implied_growth_pct":     implied_growth,
        "sector_growth_baseline": float(sector_pe),
        "growth_premium_pct":     growth_premium,
        "implied_growth_label":   implied_growth_label,
        "analyst_target_mean":    inputs.get("analyst_target_mean"),
        "analyst_target_high":    inputs.get("analyst_target_high"),
        "analyst_target_low":     inputs.get("analyst_target_low"),
        "analyst_count":          inputs.get("analyst_count"),
        "analyst_recommendation": inputs.get("analyst_recommendation"),
        "analyst_rec_color":      inputs.get("analyst_rec_color"),
        "inputs":            inputs,
    }


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 9: Reële Waardeschatting ===")

    # Huidige koersen uit snapshot (vermijdt dubbele download)
    prices = {}
    if snapshot:
        for t, p in snapshot.get("positions", {}).items():
            if "price" in p:
                prices[t] = p["price"]

    # Fallback: laad van opgeslagen snapshot file
    if not prices:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                saved = json.load(f)
            for t, p in saved.get("positions", {}).items():
                if "price" in p:
                    prices[t] = p["price"]

    # Laatste fallback: live per ticker ophalen
    if not prices:
        import yfinance as yf
        for t in POSITIONS:
            try:
                hist = yf.Ticker(t).history(period="2d", interval="1d")
                prices[t] = float(hist["Close"].dropna().iloc[-1])
            except Exception:
                prices[t] = None

    results = {}
    for ticker in POSITIONS:
        price = prices.get(ticker)
        if price is None:
            logger.warning(f"  {ticker}: geen koers beschikbaar")
            results[ticker] = {"ticker": ticker, "error": "geen koers"}
            continue

        logger.info(f"  {ticker}: fair value berekenen @ {price:.2f}…")
        try:
            result = compute_fair_value(ticker, price)
            fv  = result.get("fair_value")
            mos = result.get("margin_of_safety")
            logger.info(f"    Fair value: {fv}  |  Margin of safety: {mos}%  |  {result.get('zone','')}")
            results[ticker] = result
        except Exception as e:
            logger.warning(f"    {ticker}: FAILED — {e}")
            results[ticker] = {"ticker": ticker, "error": str(e)}

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "valuations":   results,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "valuation.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Waarderingen opgeslagen -> {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'Ticker':<12} {'Koers':>8}  {'Fair Value':>10}  {'MoS%':>6}  Zone")
    print("-" * 60)
    for t, v in result["valuations"].items():
        if "error" in v:
            print(f"{t:<12} ERROR  {v['error']}")
            continue
        p   = v.get("current_price", 0)
        fv  = v.get("fair_value") or 0
        mos = v.get("margin_of_safety") or 0
        cur = "$" if POSITIONS[t]["currency"] == "USD" else "e"
        print(f"{t:<12} {cur}{p:>7.2f}  {cur}{fv:>9.2f}  {mos:>+6.1f}%  {v.get('zone','')}")

"""Agent 10 — Macro Correlatie Tracker
Berekent correlaties tussen posities en macro-factoren (90 dagen dagelijkse returns).
Onthult verborgen macro-blootstelling en portfolio-concentratie.
Output: data/macro_correlation.json
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
except ImportError:
    raise ImportError("Installeer numpy: pip install numpy")

try:
    from config import POSITIONS, MACRO_TICKERS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, MACRO_TICKERS, DATA_DIR

logger = logging.getLogger(__name__)

MIN_OBSERVATIONS = 30   # minimaal aantal handelsdagen voor betrouwbare correlatie
CORR_FACTOR_TICKERS = {
    "S&P 500":  "^GSPC",
    "VIX":      "^VIX",
    "EUR/USD":  "EURUSD=X",
    "WTI Olie": "CL=F",
    "10Y Rente": "^TNX",
}


# ── Returns berekenen ─────────────────────────────────────────────────────

def _pct_returns(series) -> list[float]:
    vals = [float(v) for v in series if v is not None]
    if len(vals) < 2:
        return []
    return [(vals[i] - vals[i-1]) / abs(vals[i-1]) * 100
            for i in range(1, len(vals)) if vals[i-1] != 0]


def download_returns(period: str = "3mo") -> dict[str, list[float]]:
    """Download dagelijkse returns voor alle posities + macro-factoren."""
    import yfinance as yf

    all_tickers = list(POSITIONS.keys()) + list(CORR_FACTOR_TICKERS.values())
    logger.info(f"  Downloaden {len(all_tickers)} tickers ({period})…")

    data = yf.download(
        all_tickers, period=period, interval="1d",
        auto_adjust=True, progress=False, group_by="ticker",
    )

    returns = {}

    # Posities
    for ticker in POSITIONS:
        try:
            if len(all_tickers) == 1:
                series = data["Close"].dropna().tolist()
            else:
                series = data[ticker]["Close"].dropna().tolist()
            r = _pct_returns(series)
            if len(r) >= MIN_OBSERVATIONS:
                returns[ticker] = r
                logger.info(f"    {ticker}: {len(r)} datapunten")
            else:
                logger.warning(f"    {ticker}: te weinig data ({len(r)} < {MIN_OBSERVATIONS})")
        except Exception as e:
            logger.warning(f"    {ticker}: FAILED — {e}")

    # Macro-factoren
    for label, yticker in CORR_FACTOR_TICKERS.items():
        try:
            series = data[yticker]["Close"].dropna().tolist()
            r = _pct_returns(series)
            if len(r) >= MIN_OBSERVATIONS:
                returns[label] = r
                logger.info(f"    {label}: {len(r)} datapunten")
        except Exception as e:
            logger.warning(f"    {label}: FAILED — {e}")

    return returns


# ── Correlatiematrix ──────────────────────────────────────────────────────

def align_series(returns: dict[str, list]) -> tuple[list[str], np.ndarray]:
    """Aligneer alle series op gelijke lengte (kortste bepaalt)."""
    names  = list(returns.keys())
    length = min(len(v) for v in returns.values())
    matrix = np.array([returns[n][-length:] for n in names])
    return names, matrix


def compute_correlations(returns: dict) -> dict:
    """Pearson correlatiematrix voor alle series."""
    names, matrix = align_series(returns)
    corr = np.corrcoef(matrix)

    result = {}
    for i, n in enumerate(names):
        result[n] = {}
        for j, m in enumerate(names):
            result[n][m] = round(float(corr[i, j]), 3)
    return result


# ── Portfolio betas ───────────────────────────────────────────────────────

def compute_portfolio_betas(returns: dict, snapshot: dict | None) -> dict:
    """OLS-regressie: portfolio return ~ macro-factor return."""
    # Bereken gewichten op basis van huidige positiewaarden
    positions_data = snapshot.get("positions", {}) if snapshot else {}
    eurusd = snapshot.get("macro", {}).get("EUR/USD", {}).get("value", 1.10) if snapshot else 1.10

    weights = {}
    total   = 0.0
    for ticker, cfg in POSITIONS.items():
        p = positions_data.get(ticker, {})
        price = p.get("price")
        if price:
            val = price * cfg["shares"]
            if cfg["currency"] == "USD":
                val /= eurusd
            weights[ticker] = val
            total += val

    if total == 0:
        logger.warning("  Geen positiewaarden beschikbaar — gelijke gewichten")
        n = len(POSITIONS)
        weights = {t: 1/n for t in POSITIONS}
        total   = 1.0

    w = {t: v / total for t, v in weights.items()}

    # Portfolio dagelijkse return = gewogen som van positie-returns
    pos_tickers = [t for t in POSITIONS if t in returns]
    if not pos_tickers:
        return {}

    names, matrix = align_series({t: returns[t] for t in pos_tickers if t in returns})
    pos_weights   = np.array([w.get(t, 0) for t in names])
    port_returns  = matrix.T @ pos_weights  # shape: (T,)

    betas = {}
    for factor in CORR_FACTOR_TICKERS:
        if factor not in returns:
            continue
        factor_returns = np.array(returns[factor][-len(port_returns):])
        if len(factor_returns) != len(port_returns):
            min_len = min(len(factor_returns), len(port_returns))
            factor_returns = factor_returns[-min_len:]
            port_ret       = port_returns[-min_len:]
        else:
            port_ret = port_returns

        try:
            slope, _ = np.polyfit(factor_returns, port_ret, 1)
            betas[factor] = round(float(slope), 3)
        except Exception:
            betas[factor] = None

    return betas


# ── Concentratie HHI ──────────────────────────────────────────────────────

def concentration_hhi(corr: dict, tickers: list[str]) -> float:
    """Gemiddelde gekwadrateerde correlatie tussen posities (0=onafhankelijk, 1=identiek)."""
    pairs = [
        corr[t1][t2] ** 2
        for i, t1 in enumerate(tickers)
        for t2 in tickers[i+1:]
        if t1 in corr and t2 in corr.get(t1, {})
    ]
    return round(sum(pairs) / len(pairs), 3) if pairs else 0.0


# ── Interpretatie ─────────────────────────────────────────────────────────

def interpret_correlation(factor: str, r: float) -> str:
    abs_r = abs(r)
    richting = "positief" if r >= 0 else "negatief"
    if abs_r >= 0.6:
        sterkte = "Sterke"
    elif abs_r >= 0.3:
        sterkte = "Matige"
    else:
        sterkte = "Lage"

    descriptions = {
        "S&P 500":  f"{sterkte} {richting} correlatie met de markt — portfolio beweegt {'mee' if r>0 else 'tegen'}",
        "VIX":      f"{sterkte} {'angst vergroot verlies' if r<0 else 'veerkracht bij angst'} (VIX-correlatie {richting})",
        "EUR/USD":  f"{sterkte} valuta-blootstelling — sterkere euro is {'gunstig' if r>0 else 'ongunstig'} voor rendement",
        "WTI Olie": f"{sterkte} olie-blootstelling ({richting})",
        "10Y Rente": f"{sterkte} rente-gevoeligheid — hogere rente is {'gunstig' if r>0 else 'ongunstig'}",
    }
    return descriptions.get(factor, f"{sterkte} {richting} correlatie")


def interpret_beta(factor: str, beta: float | None) -> str:
    if beta is None:
        return "Geen data"
    if factor == "S&P 500":
        if beta > 1.3:   return f"Hoge beta ({beta:.2f}) — beweegt harder dan S&P 500"
        if beta > 0.8:   return f"Beta {beta:.2f} — volgt de markt"
        if beta > 0:     return f"Lage beta ({beta:.2f}) — defensiever dan markt"
        return           f"Negatieve beta ({beta:.2f}) — beweegt tegen de markt"
    if factor == "VIX":
        if beta < -0.5:  return f"Beta {beta:.2f} — portfolio daalt hard bij angst"
        if beta < 0:     return f"Beta {beta:.2f} — licht negatief bij angst"
        return           f"Beta {beta:.2f} — ongewoon, portfolio stijgt bij VIX-piek"
    return f"Beta: {beta:.2f}"


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 10: Macro Correlatie ===")

    # Laad snapshot voor gewichten
    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                snapshot = json.load(f)

    returns = download_returns(period="3mo")

    if len(returns) < 3:
        logger.error("Te weinig data voor correlatie-analyse.")
        return {"error": "insufficient_data", "generated_at": datetime.now(timezone.utc).isoformat()}

    pos_tickers = [t for t in POSITIONS if t in returns]
    factors     = [f for f in CORR_FACTOR_TICKERS if f in returns]

    all_keys = pos_tickers + factors
    corr     = compute_correlations({k: returns[k] for k in all_keys})

    # Correlatie posities × factoren
    pos_factor_corr = {}
    for ticker in pos_tickers:
        pos_factor_corr[ticker] = {}
        for factor in factors:
            r = corr.get(ticker, {}).get(factor, 0)
            pos_factor_corr[ticker][factor] = {
                "r":           r,
                "interpretation": interpret_correlation(factor, r),
            }

    # Positie-onderlinge correlaties
    pos_pos_corr = {
        t1: {t2: corr.get(t1, {}).get(t2) for t2 in pos_tickers}
        for t1 in pos_tickers
    }

    # Portfolio betas
    betas = compute_portfolio_betas(returns, snapshot)
    beta_interpretations = {
        f: {"beta": b, "interpretation": interpret_beta(f, b)}
        for f, b in betas.items()
    }

    # Concentratie
    hhi   = concentration_hhi(corr, pos_tickers)
    if hhi > 0.4:
        hhi_verdict = "Hoge concentratie — posities bewegen sterk samen"
    elif hhi > 0.2:
        hhi_verdict = "Matige correlatie — enige overlap in blootstelling"
    else:
        hhi_verdict = "Lage correlatie — goede spreiding binnen portfolio"

    logger.info(f"  Concentratie HHI: {hhi} — {hhi_verdict}")
    for f, b in betas.items():
        logger.info(f"  Beta {f}: {b}")

    output = {
        "generated_at":         datetime.now(timezone.utc).isoformat(),
        "observations":         min(len(v) for v in returns.values()),
        "pos_factor_corr":      pos_factor_corr,
        "pos_pos_corr":         pos_pos_corr,
        "portfolio_betas":      beta_interpretations,
        "concentration_hhi":    hhi,
        "concentration_verdict": hhi_verdict,
        "tickers_analyzed":     pos_tickers,
        "factors_analyzed":     factors,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "macro_correlation.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Correlaties opgeslagen -> {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\nPortfolio betas:")
    for f, b in result.get("portfolio_betas", {}).items():
        print(f"  {f:<14} beta={b['beta']}  —  {b['interpretation']}")
    print(f"\nConcentratie HHI: {result.get('concentration_hhi')} — {result.get('concentration_verdict')}")

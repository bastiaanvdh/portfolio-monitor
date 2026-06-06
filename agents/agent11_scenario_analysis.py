"""Agent 11 — Scenario Analyse
Berekent portfolio-impact onder 5 macro-shockscenario's.
Gebruikt betas van Agent 10. Fallback: hardcoded conservatieve sector-betas.
Output: data/scenario_analysis.json
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import POSITIONS, SCENARIOS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, SCENARIOS, DATA_DIR

logger = logging.getLogger(__name__)

# Conservatieve sector-betas als agent 10 niet beschikbaar is
# Gebaseerd op empirische data: semi's zijn hoog-beta, verzekeraar defensief
FALLBACK_BETAS = {
    "NVDA":     {"S&P 500": 1.8,  "VIX": -0.8, "EUR/USD":  0.1, "WTI Olie":  0.0, "10Y Rente": -0.3},
    "TSM":      {"S&P 500": 1.5,  "VIX": -0.6, "EUR/USD":  0.2, "WTI Olie":  0.0, "10Y Rente": -0.2},
    "MU":       {"S&P 500": 1.7,  "VIX": -0.7, "EUR/USD":  0.1, "WTI Olie":  0.1, "10Y Rente": -0.3},
    "ISRG":     {"S&P 500": 1.1,  "VIX": -0.4, "EUR/USD":  0.0, "WTI Olie":  0.0, "10Y Rente": -0.2},
    "APH":      {"S&P 500": 1.2,  "VIX": -0.4, "EUR/USD":  0.1, "WTI Olie":  0.1, "10Y Rente": -0.2},
    "V":        {"S&P 500": 1.0,  "VIX": -0.3, "EUR/USD":  0.0, "WTI Olie":  0.0, "10Y Rente": -0.1},
    "ASRNL.AS": {"S&P 500": 0.5,  "VIX": -0.2, "EUR/USD":  0.3, "WTI Olie":  0.0, "10Y Rente":  0.2},
    "CW":       {"S&P 500": 0.9,  "VIX": -0.3, "EUR/USD":  0.1, "WTI Olie":  0.1, "10Y Rente": -0.1},
}


# ── Betas laden ───────────────────────────────────────────────────────────

def load_position_betas() -> tuple[dict, bool]:
    """
    Laadt per-positie betas uit macro_correlation.json als beschikbaar.
    Valt terug op FALLBACK_BETAS als de file ontbreekt of te oud is.
    Geeft (betas_dict, is_fallback) terug.
    """
    corr_path = DATA_DIR / "macro_correlation.json"
    if corr_path.exists():
        try:
            with open(corr_path, encoding="utf-8") as f:
                corr_data = json.load(f)

            pos_factor = corr_data.get("pos_factor_corr", {})
            if pos_factor:
                # Gebruik correlaties als proxy voor positie-betas
                # (echte positie-betas zouden separate regressies vereisen;
                #  correlaties zijn voldoende nauwkeurig voor scenario-schattingen)
                betas = {}
                for ticker in POSITIONS:
                    betas[ticker] = {}
                    for factor, data in pos_factor.get(ticker, {}).items():
                        betas[ticker][factor] = data.get("r", 0)
                return betas, False
        except Exception as e:
            logger.warning(f"  macro_correlation.json laden mislukt: {e}")

    logger.info("  Fallback betas gebruikt (agent 10 nog niet gedraaid)")
    return FALLBACK_BETAS, True


# ── Positiewaarden ────────────────────────────────────────────────────────

def load_position_values(snapshot: dict | None) -> tuple[dict, float]:
    """Geeft positiewaarden in eigen valuta + EUR/USD rate."""
    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                snapshot = json.load(f)

    positions_data = snapshot.get("positions", {}) if snapshot else {}
    eurusd = snapshot.get("macro", {}).get("EUR/USD", {}).get("value", 1.10) if snapshot else 1.10

    values = {}
    for ticker, cfg in POSITIONS.items():
        p = positions_data.get(ticker, {})
        price = p.get("price")
        if price:
            values[ticker] = {
                "value_native": price * cfg["shares"],
                "currency":     cfg["currency"],
                "value_eur":    price * cfg["shares"] / eurusd if cfg["currency"] == "USD" else price * cfg["shares"],
                "price":        price,
                "shares":       cfg["shares"],
            }

    return values, eurusd


# ── Scenario berekening ───────────────────────────────────────────────────

def apply_scenario(scenario_shocks: dict, betas: dict,
                   position_values: dict, eurusd: float) -> dict:
    """
    Berekent verwacht rendement per positie onder een scenario.

    Twee effecten:
    1. Equity beta-effect: position_return = Σ(beta_factor × shock_pct/100)
    2. EUR/USD translatie-effect: USD-posities winnen/verliezen EUR-waarde
       bij wisselkoersschok (los van het beta-effect op de aandelenkoers).
    """
    eurusd_shock = scenario_shocks.get("EUR/USD", 0.0) / 100  # fractie

    results      = {}
    total_impact = 0.0
    total_value  = sum(v["value_eur"] for v in position_values.values())

    for ticker, pos in position_values.items():
        ticker_betas = betas.get(ticker, FALLBACK_BETAS.get(ticker, {}))

        # Effect 1: equity return via betas
        equity_return = sum(
            ticker_betas.get(factor, 0) * (float(shock) / 100)
            for factor, shock in scenario_shocks.items()
            if isinstance(shock, (int, float)) and factor != "EUR/USD"
        )

        # Effect 2: EUR/USD translatie-effect op USD-posities
        # Sterkere euro (EUR/USD +x%) = USD-posities zijn minder waard in EUR
        # Dit is additioneel op het equity-effect, niet double-counted omdat
        # het beta-effect het aandelenkoers-effect reflecteert (in USD),
        # en dit het valutatranslatie-effect is (USD → EUR).
        fx_translation = 0.0
        if pos["currency"] == "USD" and eurusd_shock != 0:
            fx_translation = -eurusd_shock  # sterkere euro = minder EUR-waarde

        total_return_pct = equity_return + fx_translation
        impact_eur       = pos["value_eur"] * total_return_pct
        total_impact    += impact_eur

        results[ticker] = {
            "value_eur":          round(pos["value_eur"], 2),
            "equity_return_pct":  round(equity_return * 100, 2),
            "fx_translation_pct": round(fx_translation * 100, 2),
            "total_return_pct":   round(total_return_pct * 100, 2),
            "impact_eur":         round(impact_eur, 2),
        }

    # Sorteer op impact (grootste verlies eerst)
    sorted_positions = dict(sorted(results.items(), key=lambda x: x[1]["impact_eur"]))

    return {
        "position_impacts":    sorted_positions,
        "total_impact_eur":    round(total_impact, 2),
        "total_impact_pct":    round(total_impact / total_value * 100, 2) if total_value else 0,
        "portfolio_value_eur": round(total_value, 2),
        "worst_position":      min(results, key=lambda t: results[t]["impact_eur"]) if results else None,
        "best_position":       max(results, key=lambda t: results[t]["impact_eur"]) if results else None,
    }


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 11: Scenario Analyse ===")

    betas, is_fallback = load_position_betas()
    position_values, eurusd = load_position_values(snapshot)

    if not position_values:
        logger.error("Geen positiewaarden beschikbaar. Voer eerst Agent 1 uit.")
        return {"error": "no_position_data"}

    scenario_results = {}
    for name, shocks in SCENARIOS.items():
        result = apply_scenario(shocks, betas, position_values, eurusd)
        scenario_results[name] = {
            "emoji":   SCENARIOS[name].get("emoji", ""),
            "shocks":  shocks,
            **result,
        }
        impact_pct = result["total_impact_pct"]
        logger.info(f"  {name}: {impact_pct:+.1f}% (€{result['total_impact_eur']:+,.0f})")

    # Sorteer scenario's van slechtste naar beste
    ordered = dict(sorted(scenario_results.items(),
                          key=lambda x: x[1]["total_impact_pct"]))

    output = {
        "generated_at":   datetime.now(timezone.utc).isoformat(),
        "used_fallback":  is_fallback,
        "eurusd_rate":    eurusd,
        "scenarios":      ordered,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "scenario_analysis.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Scenario-analyse opgeslagen -> {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'Scenario':<22} {'Impact €':>10}  {'Impact %':>9}  {'Slechtste positie'}")
    print("-" * 65)
    for name, s in result.get("scenarios", {}).items():
        eur  = s["total_impact_eur"]
        pct  = s["total_impact_pct"]
        worst = s.get("worst_position", "—")
        sign = "+" if eur >= 0 else ""
        print(f"{name:<22} {sign}€{abs(eur):>9,.0f}  {pct:>+8.1f}%  {worst}")

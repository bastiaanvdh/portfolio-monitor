"""Agent 19 — EUR/USD Valutablootstelling
Analyseert valutarisico voor een Nederlander met overwegend USD-portfolio:
- Exacte USD/EUR-splitsen van het portfolio
- Gevoeligheidstabel: wat doet EUR/USD +5/-10% met koopkracht?
- Historische EUR/USD-beweging vs portfolio (correlatie)
Output: data/currency.json

Gebruik:
  py main.py currency            → valuta-analyse standalone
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
    raise ImportError(f"pip install yfinance numpy: {e}")

try:
    from config import POSITIONS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, DATA_DIR

logger = logging.getLogger(__name__)

# Gevoeligheidsstappen (%) voor EUR/USD-simulatie
SENSITIVITY_STEPS = [-15, -10, -5, +5, +10, +15]


def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 19: EUR/USD Valutablootstelling ===")

    # Snapshot laden
    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                snapshot = json.load(f)
        else:
            snapshot = {}

    positions_snap = snapshot.get("positions", {})
    macro          = snapshot.get("macro", {})
    eurusd_now     = float((macro.get("EUR/USD") or {}).get("value") or 1.10)

    # ── Valuta-opdeling portfolio ─────────────────────────────────────────
    usd_value_native = 0.0   # som in USD
    eur_value_native = 0.0   # som in EUR

    pos_breakdown = {}
    for ticker, cfg in POSITIONS.items():
        p = positions_snap.get(ticker, {})
        if "price" not in p:
            continue
        price  = float(p["price"])
        shares = int(cfg["shares"])
        curr   = cfg["currency"]
        val    = price * shares

        if curr == "USD":
            usd_value_native += val
            val_eur = val / eurusd_now
        else:
            eur_value_native += val
            val_eur = val

        pos_breakdown[ticker] = {
            "name":          cfg["name"],
            "currency":      curr,
            "value_native":  round(float(val), 2),
            "value_eur":     round(float(val_eur), 2),
        }

    total_usd_as_eur = usd_value_native / eurusd_now
    total_eur_native = eur_value_native
    total_eur        = total_usd_as_eur + total_eur_native

    usd_weight = total_usd_as_eur / total_eur * 100 if total_eur > 0 else 0
    eur_weight = total_eur_native / total_eur * 100 if total_eur > 0 else 0

    logger.info(f"  USD-blootstelling: {usd_weight:.1f}%  (EUR {total_usd_as_eur:,.0f})")
    logger.info(f"  EUR-blootstelling: {eur_weight:.1f}%  (EUR {total_eur_native:,.0f})")

    # ── Gevoeligheidstabel ────────────────────────────────────────────────
    # Alleen USD-posities worden beïnvloed door EUR/USD-beweging
    sensitivity = []
    for step in SENSITIVITY_STEPS:
        new_eurusd   = eurusd_now * (1 + step / 100)
        new_usd_eur  = usd_value_native / new_eurusd
        new_total    = new_usd_eur + total_eur_native
        delta_eur    = new_total - total_eur
        delta_pct    = delta_eur / total_eur * 100 if total_eur > 0 else 0

        sensitivity.append({
            "eurusd_change_pct": step,
            "new_eurusd":        round(float(new_eurusd), 4),
            "portfolio_eur":     round(float(new_total), 2),
            "delta_eur":         round(float(delta_eur), 2),
            "delta_pct":         round(float(delta_pct), 2),
        })

    # ── Historische EUR/USD vs portfolio-waarde ───────────────────────────
    history_file = DATA_DIR / "portfolio_history.json"
    correlation  = None
    hist_dates   = []
    hist_eurusd  = []
    hist_portval = []

    if history_file.exists():
        try:
            with open(history_file, encoding="utf-8") as f:
                hist = json.load(f)
            entries = hist.get("entries", [])
            if len(entries) >= 10:
                for e in entries:
                    if e.get("eurusd") and e.get("total_eur"):
                        hist_dates.append(e["date"])
                        hist_eurusd.append(float(e["eurusd"]))
                        hist_portval.append(float(e["total_eur"]))

                if len(hist_dates) >= 10:
                    fx_arr   = np.array(hist_eurusd)
                    port_arr = np.array(hist_portval)
                    corr_mat = np.corrcoef(fx_arr, port_arr)
                    correlation = round(float(corr_mat[0, 1]), 4)
                    logger.info(f"  EUR/USD-portfolio correlatie (Pearson): {correlation:.3f}")
        except Exception as e:
            logger.warning(f"  Correlatie berekening mislukt: {e}")

    # ── Interpretatie ─────────────────────────────────────────────────────
    if usd_weight >= 80:
        exposure_verdict = f"{usd_weight:.0f}% USD — hoge valutarisico. EUR-appreciatie verlaagt portefeuillewaarde."
    elif usd_weight >= 60:
        exposure_verdict = f"{usd_weight:.0f}% USD — aanzienlijk valutarisico. Overweeg EUR-afdekking of meer EUR-posities."
    elif usd_weight >= 40:
        exposure_verdict = f"{usd_weight:.0f}% USD — gemengde blootstelling. Redelijk gediversifieerd over valuta."
    else:
        exposure_verdict = f"{usd_weight:.0f}% USD — overwegend EUR. Relatief laag valutarisico."

    if correlation is not None:
        if correlation < -0.5:
            corr_label = "Sterke negatieve correlatie: portfolio stijgt als EUR/USD daalt (USD wordt sterker)."
        elif correlation < -0.2:
            corr_label = "Lichte negatieve correlatie: EUR/USD-stijging drukt portefeuillewaarde iets."
        elif correlation > 0.5:
            corr_label = "Sterke positieve correlatie: portfolio beweegt mee met EUR/USD."
        else:
            corr_label = "Weinig correlatie: EUR/USD en portfolio bewegen grotendeels onafhankelijk."
    else:
        corr_label = "Onvoldoende historie voor correlatieberekening (min. 10 datapunten)."

    output = {
        "generated_at":        datetime.now(timezone.utc).isoformat(),
        "eurusd_current":      eurusd_now,
        "total_portfolio_eur": round(float(total_eur), 2),
        "usd_exposure": {
            "value_usd":    round(float(usd_value_native), 2),
            "value_eur":    round(float(total_usd_as_eur), 2),
            "weight_pct":   round(float(usd_weight), 2),
        },
        "eur_exposure": {
            "value_eur":    round(float(total_eur_native), 2),
            "weight_pct":   round(float(eur_weight), 2),
        },
        "exposure_verdict":   exposure_verdict,
        "sensitivity":        sensitivity,
        "correlation_eurusd_portfolio": correlation,
        "correlation_label":  corr_label,
        "position_breakdown": pos_breakdown,
        "history_datapoints": len(hist_dates),
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "currency.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Valuta-analyse opgeslagen => {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\nEUR/USD nu: {result['eurusd_current']:.4f}")
    print(f"USD-blootstelling: {result['usd_exposure']['weight_pct']:.1f}% (EUR {result['usd_exposure']['value_eur']:,.0f})")
    print(f"EUR-blootstelling: {result['eur_exposure']['weight_pct']:.1f}% (EUR {result['eur_exposure']['value_eur']:,.0f})")
    print(f"\nGevoeligheidstabel:")
    print(f"{'EUR/USD +/-':>12}  {'Nieuwe EUR/USD':>14}  {'Portfolio EUR':>14}  {'Delta EUR':>10}  {'Delta %':>8}")
    print("-" * 65)
    for s in result["sensitivity"]:
        sign = "+" if s["eurusd_change_pct"] > 0 else ""
        print(f"{sign}{s['eurusd_change_pct']:>11}%  {s['new_eurusd']:>14.4f}  "
              f"{s['portfolio_eur']:>14,.0f}  {s['delta_eur']:>+10,.0f}  {s['delta_pct']:>+7.1f}%")
    print(f"\n{result['exposure_verdict']}")
    print(f"Correlatie: {result['correlation_label']}")

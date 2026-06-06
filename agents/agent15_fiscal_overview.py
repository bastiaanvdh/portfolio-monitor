"""Agent 15 — Fiscaal Overzicht + Rebalancing Calculator
Berekent:
- Kostprijs, huidige waarde en ongerealiseerde winst per positie (in EUR)
- Box 3 schatting (fictief rendement × tarief voor 2025)
- Rebalancing advies op basis van TARGET_WEIGHTS uit config

Output: data/fiscal.json

Gebruik:
  py main.py fiscal              → fiscaal overzicht standalone
  Automatisch in extended-run

Disclaimer: uitsluitend ter indicatie. Raadpleeg een belastingadviseur voor
            uw officiële Box 3-aangifte.
"""
import json
import logging
from datetime import datetime, timezone, date
from pathlib import Path

try:
    from config import POSITIONS, TARGET_WEIGHTS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, TARGET_WEIGHTS, DATA_DIR

logger = logging.getLogger(__name__)

# ── Box 3 parameters (aanpassen als tarieven wijzigen) ────────────────────
BOX3_FICTITIOUS_RETURN_RATE = 0.0588   # 5.88% — 2025 belastingdienst tarief
BOX3_TAX_RATE               = 0.36     # 36% box 3
BOX3_VRIJSTELLING           = 57_000   # vrijstelling per persoon 2025 (EUR)

# ── Minimum trade drempel voor rebalancing ────────────────────────────────
MIN_REBALANCE_EUR = 250   # kleinere afwijkingen niet tonen


# ── Posities berekeningen ─────────────────────────────────────────────────

def calc_positions(snapshot: dict) -> tuple[dict, float, float, float]:
    """
    Berekent kostprijs, marktwaarde en winst/verlies per positie in EUR.
    Retourneert (positions_data, total_cost, total_value, total_gain)
    """
    positions  = snapshot.get("positions", {})
    macro      = snapshot.get("macro", {})
    eurusd     = float((macro.get("EUR/USD") or {}).get("value") or 1.10)

    pos_data       = {}
    total_cost_eur = 0.0
    total_val_eur  = 0.0

    for ticker, cfg in POSITIONS.items():
        p = positions.get(ticker, {})
        if "error" in p:
            pos_data[ticker] = {
                "name":    cfg["name"],
                "error":   p.get("error", "data niet beschikbaar"),
                "shares":  cfg["shares"],
                "currency": cfg["currency"],
            }
            continue

        shares   = int(cfg["shares"])
        cost     = float(cfg["cost_basis"])
        currency = cfg["currency"]
        price    = float(p.get("price") or cost)   # fallback: kostprijs

        if currency == "USD":
            cost_eur  = cost  * shares / eurusd
            val_eur   = price * shares / eurusd
        else:
            cost_eur  = cost  * shares
            val_eur   = price * shares

        gain_eur  = val_eur - cost_eur
        gain_pct  = (gain_eur / cost_eur * 100.0) if cost_eur > 0 else 0.0

        total_cost_eur += cost_eur
        total_val_eur  += val_eur

        pos_data[ticker] = {
            "name":               cfg["name"],
            "shares":             shares,
            "currency":           currency,
            "cost_basis":         cost,
            "current_price":      price,
            "cost_total_eur":     round(float(cost_eur), 2),
            "value_total_eur":    round(float(val_eur), 2),
            "unrealized_gain_eur": round(float(gain_eur), 2),
            "unrealized_gain_pct": round(float(gain_pct), 2),
        }

    total_gain_eur = total_val_eur - total_cost_eur
    return pos_data, total_cost_eur, total_val_eur, total_gain_eur


# ── Box 3 schatting ───────────────────────────────────────────────────────

def calc_box3(portfolio_value_eur: float) -> dict:
    """
    Schat de Box 3 belasting o.b.v. fictiefrendementmethode 2025.
    Let op: vrijstelling per partner niet verdubbeld, gebruik hier enkelvoudig.
    """
    belast_vermogen  = max(0.0, portfolio_value_eur - BOX3_VRIJSTELLING)
    fictief_rendement = belast_vermogen * BOX3_FICTITIOUS_RETURN_RATE
    geschatte_belasting = fictief_rendement * BOX3_TAX_RATE
    effectief_tarief    = (geschatte_belasting / portfolio_value_eur * 100.0) if portfolio_value_eur > 0 else 0.0

    return {
        "jaar":                     2025,
        "peildatum":                "1 januari",
        "portfolio_waarde_eur":     round(float(portfolio_value_eur), 2),
        "heffingsvrij_vermogen":    BOX3_VRIJSTELLING,
        "belast_vermogen_eur":      round(float(belast_vermogen), 2),
        "fictief_rendement_pct":    round(BOX3_FICTITIOUS_RETURN_RATE * 100.0, 2),
        "fictief_rendement_eur":    round(float(fictief_rendement), 2),
        "belastingtarief_pct":      round(BOX3_TAX_RATE * 100.0, 0),
        "geschatte_belasting_eur":  round(float(geschatte_belasting), 2),
        "effectief_tarief_pct":     round(float(effectief_tarief), 3),
        "disclaimer": (
            "Schatting o.b.v. heffingsgrondslag methode. Werkelijke Box 3 aangifte "
            "vereist exacte waarden op 1 januari en overig spaarvermogen. "
            "Raadpleeg een belastingadviseur."
        ),
    }


# ── Rebalancing calculator ────────────────────────────────────────────────

def calc_rebalancing(pos_data: dict, total_value_eur: float) -> list:
    """
    Berekent rebalancing-advies o.b.v. TARGET_WEIGHTS uit config.
    Retourneert gesorteerde lijst van aanbevolen trades (> MIN_REBALANCE_EUR afwijking).
    """
    if total_value_eur <= 0:
        return []

    # Som van target weights valideren (mag afwijken; normaliseer)
    total_target = sum(TARGET_WEIGHTS.values())
    if abs(total_target - 1.0) > 0.02:
        logger.warning(f"  TARGET_WEIGHTS sommen naar {total_target:.2f}, niet 1.00. Normaliseren.")

    trades = []
    for ticker, pos in pos_data.items():
        if "error" in pos:
            continue

        current_val = pos.get("value_total_eur", 0.0)
        current_w   = current_val / total_value_eur if total_value_eur > 0 else 0.0

        target_w    = TARGET_WEIGHTS.get(ticker, 0.0) / total_target  # genormaliseerd
        target_val  = target_w * total_value_eur

        delta_eur   = target_val - current_val
        delta_pct   = (current_w - target_w) * 100.0   # hoeveel over/onder target

        if abs(delta_eur) < MIN_REBALANCE_EUR:
            continue   # verwaarloosbaar

        action = "Bijkopen" if delta_eur > 0 else "Reduceren"
        trades.append({
            "ticker":            ticker,
            "name":              pos.get("name", ticker),
            "current_weight_pct": round(current_w * 100.0, 2),
            "target_weight_pct":  round(target_w * 100.0, 2),
            "delta_weight_pct":   round(float(delta_pct), 2),
            "delta_eur":          round(float(delta_eur), 0),
            "action":             action,
        })

    # Sorteer: grootste afwijking (absoluut) eerst
    return sorted(trades, key=lambda x: abs(x["delta_eur"]), reverse=True)


# ── Main ──────────────────────────────────────────────────────────────────

def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 15: Fiscaal Overzicht ===")

    # Snapshot laden
    if snapshot is None:
        snap_path = DATA_DIR / "market_snapshot.json"
        if snap_path.exists():
            with open(snap_path, encoding="utf-8") as f:
                snapshot = json.load(f)
        else:
            snapshot = {}

    macro  = snapshot.get("macro", {})
    eurusd = float((macro.get("EUR/USD") or {}).get("value") or 1.10)

    # Positie-berekeningen
    pos_data, total_cost, total_val, total_gain = calc_positions(snapshot)

    total_gain_pct = (total_gain / total_cost * 100.0) if total_cost > 0 else 0.0

    # Box 3
    box3 = calc_box3(total_val)

    # Rebalancing
    rebalancing = calc_rebalancing(pos_data, total_val)

    # Gewichten overzicht
    weights = {}
    for ticker, pos in pos_data.items():
        if "error" in pos:
            continue
        val = pos.get("value_total_eur", 0.0)
        weights[ticker] = {
            "current_pct": round(val / total_val * 100.0, 2) if total_val > 0 else 0.0,
            "target_pct":  round(TARGET_WEIGHTS.get(ticker, 0.0) / sum(TARGET_WEIGHTS.values()) * 100.0, 2),
        }

    output = {
        "generated_at":  datetime.now(timezone.utc).isoformat(),
        "eurusd_used":   eurusd,
        "positions":     pos_data,
        "totals": {
            "cost_eur":             round(float(total_cost), 2),
            "value_eur":            round(float(total_val), 2),
            "unrealized_gain_eur":  round(float(total_gain), 2),
            "unrealized_gain_pct":  round(float(total_gain_pct), 2),
        },
        "weights":       weights,
        "box3":          box3,
        "rebalancing":   rebalancing,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "fiscal.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Fiscaal overzicht opgeslagen => {out_path}")
    logger.info(f"Totale kostprijs:   €{total_cost:,.0f}")
    logger.info(f"Totale marktwaarde: €{total_val:,.0f}")
    logger.info(f"Ongerealiseerde winst: €{total_gain:+,.0f} ({total_gain_pct:+.1f}%)")
    logger.info(f"Box 3 schatting:    €{box3['geschatte_belasting_eur']:,.0f}/jaar")
    if rebalancing:
        logger.info(f"Rebalancing ({len(rebalancing)} trades):")
        for t in rebalancing[:4]:
            logger.info(f"  {t['action']:<10} {t['ticker']:<10} €{abs(t['delta_eur']):,.0f}  ({t['current_weight_pct']:.1f}% → {t['target_weight_pct']:.1f}%)")

    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    totals = result["totals"]
    box3   = result["box3"]
    print(f"\n{'='*65}")
    print(f"{'Ticker':<12} {'Kostprijs e':>12}  {'Waarde e':>10}  {'Winst e':>10}  {'W%':>7}")
    print("-" * 65)
    for t, p in result["positions"].items():
        if "error" in p:
            continue
        c = p["cost_total_eur"]
        v = p["value_total_eur"]
        g = p["unrealized_gain_eur"]
        gp = p["unrealized_gain_pct"]
        sign = "+" if g >= 0 else ""
        print(f"{t:<12} {c:>12,.0f}  {v:>10,.0f}  {sign}{g:>9,.0f}  {gp:>+6.1f}%")
    print(f"\n{'TOTAAL':<12} {totals['cost_eur']:>12,.0f}  {totals['value_eur']:>10,.0f}  "
          f"{totals['unrealized_gain_eur']:>+10,.0f}  {totals['unrealized_gain_pct']:>+6.1f}%")
    print(f"\nBox 3 schatting 2025: €{box3['geschatte_belasting_eur']:,.0f}/jaar  "
          f"(effectief {box3['effectief_tarief_pct']:.2f}%)")
    if result["rebalancing"]:
        print(f"\nRebalancing advies:")
        for trade in result["rebalancing"]:
            sign = "+" if trade["delta_eur"] > 0 else ""
            print(f"  {trade['action']:<10} {trade['ticker']:<10} {sign}€{abs(trade['delta_eur']):,.0f}  "
                  f"({trade['current_weight_pct']:.1f}% -> {trade['target_weight_pct']:.1f}%)")

"""Agent 2 — Alert Checker
Vergelijkt live koersen met alert-zones uit config.
Output: lijst van getriggerde alerts met urgentie-niveau.
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import ALERT_ZONES, PRICE_TARGETS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import ALERT_ZONES, PRICE_TARGETS, DATA_DIR

logger = logging.getLogger(__name__)

# Urgentie-levels — koopzones (onderkant)
LEVEL_INSIDE  = "ROOD IN ZONE"        # koers zit in de alertzone
LEVEL_NEAR    = "ORANJE BIJNA"         # binnen 3% van de zone
LEVEL_BELOW   = "BLAUW ONDER ZONE"    # koers daalde onder zone
LEVEL_NONE    = "GROEN GEEN ALERT"

# Urgentie-levels — doelzones (bovenkant)
LEVEL_BULL    = "GEEL BULL TARGET"     # koers >= bull 2029 doel
LEVEL_BASE    = "GEEL BASE TARGET"     # koers >= base 2029 doel
LEVEL_NEAR_BASE = "INFO NADERT BASE"   # binnen 10% van base target


def _distance_pct(price: float, low: float, high: float) -> tuple[str, float]:
    """Geeft (positie_label, afstand_pct_tot_zone)."""
    if low <= price <= high:
        return "inside", 0.0
    elif price < low:
        dist = (low - price) / price * 100
        return "above_zone", dist   # prijs is lager dan zone (zone is een dip-koop)
    else:
        dist = (price - high) / price * 100
        return "below_zone", dist   # prijs is boven zone


def check_target_alerts(snapshot: dict) -> list[dict]:
    """Controleert of posities hun koersdoelen naderen of bereikt hebben."""
    positions = snapshot.get("positions", {})
    target_alerts = []

    for ticker, targets in PRICE_TARGETS.items():
        pos = positions.get(ticker, {})
        if "error" in pos or "price" not in pos:
            continue

        price    = pos["price"]
        bull_tgt = targets.get("bull")
        base_tgt = targets.get("base")
        bear_tgt = targets.get("bear")
        curr_sym = "$" if pos.get("currency", "USD") == "USD" else "€"

        urgency = None
        message = None

        if bull_tgt and price >= bull_tgt:
            urgency = LEVEL_BULL
            message = f"Koers {curr_sym}{price:.2f} >= bull target {curr_sym}{bull_tgt} — overweeg te reduceren"
        elif base_tgt and price >= base_tgt:
            urgency = LEVEL_BASE
            message = f"Koers {curr_sym}{price:.2f} >= base target {curr_sym}{base_tgt} — evalueer exitstrategie"
        elif base_tgt and price >= base_tgt * 0.90:
            urgency = LEVEL_NEAR_BASE
            pct_away = (base_tgt - price) / base_tgt * 100
            message = f"Koers {curr_sym}{price:.2f} — {pct_away:.1f}% verwijderd van base target {curr_sym}{base_tgt}"

        if urgency and message:
            target_alerts.append({
                "ticker":    ticker,
                "name":      pos.get("name", ticker),
                "price":     price,
                "target_type": "upside",
                "bull_target": bull_tgt,
                "base_target": base_tgt,
                "bear_target": bear_tgt,
                "urgency":   urgency,
                "message":   message,
            })
            logger.info(f"  {ticker} DOEL: {urgency} — {message}")

    return target_alerts


def check_alerts(snapshot: dict) -> list[dict]:
    positions = snapshot.get("positions", {})
    alerts    = []

    for ticker, zone in ALERT_ZONES.items():
        pos = positions.get(ticker, {})
        if "error" in pos or "price" not in pos:
            logger.warning(f"  {ticker}: geen koersdata — overgeslagen")
            continue

        price     = pos["price"]
        low, high = zone["low"], zone["high"]
        action    = zone["action"]
        position_label, dist_pct = _distance_pct(price, low, high)

        if position_label == "inside":
            urgency = LEVEL_INSIDE
            message = f"Koers ${price:.2f} zit IN de alertzone ${low}–${high} → {action}"
        elif position_label == "above_zone" and dist_pct <= 3.0:
            urgency = LEVEL_NEAR
            message = f"Koers ${price:.2f} is {dist_pct:.1f}% verwijderd van zone ${low}–${high} → {action}"
        elif position_label == "below_zone":
            urgency = LEVEL_BELOW
            message = f"Koers ${price:.2f} is BOVEN zone ${low}–${high} (zone voorbij, geen actie)"
        else:
            urgency = LEVEL_NONE
            message = f"Koers ${price:.2f} — zone ${low}–${high} nog {dist_pct:.1f}% verwijderd"

        alert = {
            "ticker":         ticker,
            "name":           pos.get("name", ticker),
            "price":          price,
            "zone_low":       low,
            "zone_high":      high,
            "action":         action,
            "position_label": position_label,
            "dist_pct":       round(dist_pct, 2),
            "urgency":        urgency,
            "message":        message,
            "day_change_pct": pos.get("day_change_pct"),
        }
        alerts.append(alert)
        logger.info(f"  {ticker}: {urgency} — {message}")

    # Sorteer: actieve alerts eerst
    priority = {LEVEL_INSIDE: 0, LEVEL_NEAR: 1, LEVEL_BELOW: 2, LEVEL_NONE: 3}
    alerts.sort(key=lambda a: priority.get(a["urgency"], 9))

    return alerts


def run(snapshot: dict | None = None) -> list[dict]:
    logger.info("=== Agent 2: Alert Checker ===")

    if snapshot is None:
        snapshot_path = DATA_DIR / "market_snapshot.json"
        if not snapshot_path.exists():
            raise FileNotFoundError(
                f"Geen snapshot gevonden op {snapshot_path}. "
                "Voer eerst Agent 1 uit."
            )
        with open(snapshot_path, encoding="utf-8") as f:
            snapshot = json.load(f)

    alerts        = check_alerts(snapshot)
    target_alerts = check_target_alerts(snapshot)

    # Sla op
    DATA_DIR.mkdir(exist_ok=True)
    alerts_path = DATA_DIR / "alerts.json"
    output = {
        "generated_at":  datetime.now(timezone.utc).isoformat(),
        "alerts":        alerts,
        "target_alerts": target_alerts,
        "active_count":  sum(1 for a in alerts if "IN ZONE" in a["urgency"] or "BIJNA" in a["urgency"]),
        "target_count":  len(target_alerts),
    }
    with open(alerts_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Alerts saved → {alerts_path}")
    active = output["active_count"]
    logger.info(f"Actieve koopzone-alerts: {active}/{len(alerts)}")
    logger.info(f"Actieve doelalerts:      {len(target_alerts)}")
    return alerts


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    alerts = run()
    print(f"\n{'='*50}")
    for a in alerts:
        print(f"{a['urgency']}  {a['ticker']} — {a['message']}")

"""Agent 17 — Sector Concentratie Analyse
Groepeert posities per sector en berekent gewichten, rendementen en concentratie (HHI).
Output: data/sector_analysis.json

Gebruik:
  py main.py sectors             → sector analyse standalone
  Automatisch in extended-run
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

try:
    from config import POSITIONS, SECTOR_MAP, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, SECTOR_MAP, DATA_DIR

logger = logging.getLogger(__name__)

# Protanopia-veilig kleurenpalet voor sectoren
SECTOR_COLORS = [
    "#378ADD", "#FAC775", "#85B7EB", "#F7A35C",
    "#B5D4F4", "#FCBB69", "#8FBCDD", "#D3A97A",
    "#5B9BD5", "#ED7D31", "#70AD47", "#FFC000",
]


def run(snapshot: dict | None = None) -> dict:
    logger.info("=== Agent 17: Sector Concentratie ===")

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
    eurusd         = float((macro.get("EUR/USD") or {}).get("value") or 1.10)

    # ── Bereken waarde en rendement per positie ───────────────────────────
    pos_details = {}
    total_val   = 0.0

    for ticker, cfg in POSITIONS.items():
        p = positions_snap.get(ticker, {})
        if "error" in p or "price" not in p:
            continue

        price   = float(p.get("price") or 0)
        shares  = int(cfg["shares"])
        cost    = float(cfg["cost_basis"])
        curr    = cfg["currency"]

        raw_val = price * shares
        val_eur = raw_val / eurusd if curr == "USD" else raw_val
        ret_pct = (price - cost) / cost * 100.0 if cost > 0 else 0.0

        pos_details[ticker] = {
            "sector":    SECTOR_MAP.get(ticker, "Overig"),
            "val_eur":   val_eur,
            "ret_pct":   float(ret_pct),
            "currency":  curr,
        }
        total_val += val_eur

    # ── Groepeer per sector ───────────────────────────────────────────────
    sectors: dict[str, dict] = {}

    for ticker, d in pos_details.items():
        sec = d["sector"]
        if sec not in sectors:
            sectors[sec] = {
                "name":      sec,
                "tickers":   [],
                "value_eur": 0.0,
                "weight_pct": 0.0,
                "weighted_return_pct": 0.0,
            }
        sectors[sec]["tickers"].append(ticker)
        sectors[sec]["value_eur"] += d["val_eur"]

    # Gewichten en gewogen rendement
    for sec, sd in sectors.items():
        w = sd["value_eur"] / total_val * 100.0 if total_val > 0 else 0.0
        sd["weight_pct"] = round(float(w), 2)

        # Gewogen gemiddeld rendement binnen sector
        sec_val = sd["value_eur"]
        wr = 0.0
        for t in sd["tickers"]:
            pd = pos_details[t]
            ticker_w = pd["val_eur"] / sec_val if sec_val > 0 else 0.0
            wr += ticker_w * pd["ret_pct"]
        sd["weighted_return_pct"] = round(float(wr), 2)
        sd["value_eur"] = round(float(sd["value_eur"]), 2)

    # ── Sector HHI (concentratie) ─────────────────────────────────────────
    # HHI = som van gekwadrateerde gewichten (0–10000 als gewichten in %)
    hhi = sum((sd["weight_pct"] / 100.0) ** 2 for sd in sectors.values())
    hhi = round(float(hhi), 4)

    if hhi > 0.5:
        hhi_verdict = "Hoog geconcentreerd — overheersende sector(en)"
    elif hhi > 0.25:
        hhi_verdict = "Matige concentratie — enkele grote sectoren"
    else:
        hhi_verdict = "Goed gespreid over meerdere sectoren"

    # ── Sorteer op gewicht ────────────────────────────────────────────────
    sorted_sectors = sorted(sectors.values(), key=lambda x: x["weight_pct"], reverse=True)

    # Voeg kleur toe per sector
    for i, sd in enumerate(sorted_sectors):
        sd["color"] = SECTOR_COLORS[i % len(SECTOR_COLORS)]

    # ── Chart data (donut) ────────────────────────────────────────────────
    chart_data = {
        "labels":      [sd["name"] for sd in sorted_sectors],
        "weights":     [sd["weight_pct"] for sd in sorted_sectors],
        "values":      [sd["value_eur"] for sd in sorted_sectors],
        "returns":     [sd["weighted_return_pct"] for sd in sorted_sectors],
        "colors":      [sd["color"] for sd in sorted_sectors],
    }

    # ── Logging ───────────────────────────────────────────────────────────
    logger.info(f"  {len(sectors)} sectoren | HHI={hhi:.3f} | {hhi_verdict}")
    for sd in sorted_sectors:
        ret_sign = "+" if sd["weighted_return_pct"] >= 0 else ""
        logger.info(f"  {sd['name']:<25} {sd['weight_pct']:>5.1f}%  rendement: {ret_sign}{sd['weighted_return_pct']:.1f}%  tickers: {', '.join(sd['tickers'])}")

    output = {
        "generated_at":    datetime.now(timezone.utc).isoformat(),
        "total_value_eur": round(float(total_val), 2),
        "eurusd_used":     eurusd,
        "sector_count":    len(sectors),
        "hhi":             hhi,
        "hhi_verdict":     hhi_verdict,
        "sectors":         sorted_sectors,
        "chart_data":      chart_data,
        "position_details": {t: {
            "sector":   d["sector"],
            "val_eur":  round(float(d["val_eur"]), 2),
            "ret_pct":  round(float(d["ret_pct"]), 2),
            "weight_pct": round(float(d["val_eur"] / total_val * 100), 2) if total_val > 0 else 0,
        } for t, d in pos_details.items()},
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "sector_analysis.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Sector analyse opgeslagen => {out_path}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'='*60}")
    print(f"{'Sector':<26} {'Gewicht':>7}  {'Waarde EUR':>11}  {'Rendement':>10}  Posities")
    print("-" * 80)
    for sd in result["sectors"]:
        rs = "+" if sd["weighted_return_pct"] >= 0 else ""
        print(f"{sd['name']:<26} {sd['weight_pct']:>6.1f}%  {sd['value_eur']:>11,.0f}  {rs}{sd['weighted_return_pct']:>+9.1f}%  {', '.join(sd['tickers'])}")
    print(f"\nHHI: {result['hhi']:.3f} — {result['hhi_verdict']}")

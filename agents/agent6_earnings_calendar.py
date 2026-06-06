"""Agent 6 — Earnings Kalender
Haalt aankomende earnings-data op per positie en berekent historisch beat-percentage.
Output: data/earnings_calendar.json
"""
import json
import logging
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

try:
    from config import POSITIONS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, DATA_DIR

logger = logging.getLogger(__name__)


# ── Earnings data ophalen ─────────────────────────────────────────────────

def fetch_earnings_data(ticker: str) -> dict:
    import yfinance as yf

    t    = yf.Ticker(ticker)
    info = t.info or {}

    result = {
        "next_earnings_date": None,
        "earnings_timing":    None,   # "before market" / "after market"
        "days_until":         None,
        "eps_estimate":       None,
        "eps_actual_last":    None,
        "beat_history":       [],
        "beat_rate_pct":      None,
        "avg_surprise_pct":   None,
        "last_4_quarters":    [],
    }

    # Volgende earnings datum
    next_date = None
    try:
        cal = t.calendar
        if cal is not None:
            # calendar kan een dict of DataFrame zijn afhankelijk van yf versie
            if hasattr(cal, "to_dict"):
                cal = cal.to_dict()
            earnings_dates = cal.get("Earnings Date", [])
            if earnings_dates:
                if isinstance(earnings_dates, list):
                    raw = earnings_dates[0]
                else:
                    raw = earnings_dates
                if hasattr(raw, "date"):
                    next_date = raw.date()
                elif isinstance(raw, str):
                    next_date = date.fromisoformat(raw[:10])
    except Exception as e:
        logger.debug(f"  {ticker} calendar: {e}")

    # Fallback: earnings_dates van yf
    if next_date is None:
        try:
            ed = t.earnings_dates
            if ed is not None and not ed.empty:
                future = ed[ed.index > datetime.now()]
                if not future.empty:
                    next_date = future.index[-1].date()
        except Exception as e:
            logger.debug(f"  {ticker} earnings_dates: {e}")

    if next_date:
        result["next_earnings_date"] = str(next_date)
        result["days_until"]         = (next_date - date.today()).days
        result["earnings_timing"]    = info.get("earningsCallTime", "onbekend")

    # EPS estimate
    try:
        result["eps_estimate"] = info.get("epsForward") or info.get("epsCurrentYear")
    except Exception:
        pass

    # Historische earnings: beat-analyse
    try:
        hist = t.earnings_history
        if hist is None or hist.empty:
            hist = t.earnings_dates
        if hist is not None and not hist.empty:
            quarters = []
            for idx, row in hist.iterrows():
                eps_est    = _safe(row, ["EPS Estimate", "epsEstimate"])
                eps_actual = _safe(row, ["Reported EPS", "epsActual"])
                if eps_est is not None and eps_actual is not None and eps_est != 0:
                    surprise_pct = round((eps_actual - eps_est) / abs(eps_est) * 100, 1)
                    beat         = bool(eps_actual >= eps_est)
                    quarters.append({
                        "date":          str(idx)[:10],
                        "eps_estimate":  round(float(eps_est), 4),
                        "eps_actual":    round(float(eps_actual), 4),
                        "surprise_pct":  float(surprise_pct),
                        "beat":          beat,
                    })

            quarters = sorted(quarters, key=lambda x: x["date"], reverse=True)[:8]
            result["last_4_quarters"] = quarters[:4]
            result["beat_history"]    = quarters

            if quarters:
                beat_count       = sum(1 for q in quarters if q["beat"])
                result["beat_rate_pct"]   = round(beat_count / len(quarters) * 100)
                surprises                 = [q["surprise_pct"] for q in quarters]
                result["avg_surprise_pct"] = round(sum(surprises) / len(surprises), 1)
                result["eps_actual_last"] = quarters[0]["eps_actual"] if quarters else None

    except Exception as e:
        logger.debug(f"  {ticker} earnings history: {e}")

    return result


def _safe(row, keys: list):
    for k in keys:
        try:
            v = row[k]
            if v is not None and str(v) not in ("nan", "None", "<NA>"):
                return v
        except (KeyError, TypeError):
            pass
    return None


# ── Urgentie bepalen ──────────────────────────────────────────────────────

def earnings_urgency(days_until: int | None) -> str:
    if days_until is None:
        return "onbekend"
    if days_until < 0:
        return "afgelopen"
    if days_until <= 7:
        return "deze week"
    if days_until <= 21:
        return "dit kwartaal"
    if days_until <= 45:
        return "komende 6 weken"
    return "ver weg"


# ── Main ──────────────────────────────────────────────────────────────────

def run() -> dict:
    logger.info("=== Agent 6: Earnings Kalender ===")

    calendar = {}
    upcoming = []   # posities met earnings binnen 45 dagen

    for ticker, cfg in POSITIONS.items():
        logger.info(f"  {ticker}: earnings ophalen…")
        try:
            data    = fetch_earnings_data(ticker)
            urgency = earnings_urgency(data.get("days_until"))
            data["urgency"] = urgency

            calendar[ticker] = {
                "name": cfg["name"],
                **data,
            }

            days = data.get("days_until")
            if days is not None and 0 <= days <= 45:
                upcoming.append({
                    "ticker":   ticker,
                    "name":     cfg["name"],
                    "date":     data["next_earnings_date"],
                    "days_until": days,
                    "urgency":  urgency,
                    "beat_rate": data.get("beat_rate_pct"),
                    "avg_surprise": data.get("avg_surprise_pct"),
                    "eps_estimate": data.get("eps_estimate"),
                })

            beat_str = f"{data['beat_rate_pct']}% beat rate" if data.get("beat_rate_pct") else "geen history"
            date_str = data.get("next_earnings_date", "onbekend")
            logger.info(f"    Volgende: {date_str} ({data.get('days_until','?')} dagen) — {beat_str}")

        except Exception as e:
            logger.warning(f"    {ticker}: FAILED — {e}")
            calendar[ticker] = {"name": cfg["name"], "error": str(e)}

    upcoming.sort(key=lambda x: x["days_until"])

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "upcoming_45d": upcoming,
        "calendar":     calendar,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "earnings_calendar.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Earnings kalender opgeslagen → {out_path}")
    logger.info(f"Aankomende earnings (≤45d): {len(upcoming)}")
    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'='*60}")
    print(f"{'Ticker':<10} {'Datum':<14} {'Dagen':>6}  {'Beat%':>6}  {'Gem. verrassing':>16}")
    print("─" * 60)
    for ticker, data in result["calendar"].items():
        if "error" in data:
            continue
        d   = data.get("next_earnings_date", "—")
        day = data.get("days_until", "?")
        br  = f"{data['beat_rate_pct']}%" if data.get("beat_rate_pct") else "—"
        avg = f"{data['avg_surprise_pct']:+.1f}%" if data.get("avg_surprise_pct") else "—"
        print(f"{ticker:<10} {str(d):<14} {str(day):>6}  {br:>6}  {avg:>16}")

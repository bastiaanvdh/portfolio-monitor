"""Agent 14 — Dividend Tracker
Haalt dividenddata op per positie: yield, ex-dividend datum, jaarlijks inkomen,
yield on cost en recente uitkeringen.
Output: data/dividends.json

Gebruik:
  py main.py dividends           → dividend overzicht standalone
  Automatisch in extended-run
"""
import json
import logging
from datetime import datetime, timezone, date
from pathlib import Path

try:
    import yfinance as yf
except ImportError:
    raise ImportError("pip install yfinance")

try:
    from config import POSITIONS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, DATA_DIR

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────

def _safe(val, fallback=None):
    """Converteert yfinance waarden veilig naar float."""
    try:
        f = float(val)
        if f != f:   # NaN check
            return fallback
        return f
    except (TypeError, ValueError):
        return fallback


def _unix_to_date(ts) -> str | None:
    """Converteert Unix-timestamp naar 'YYYY-MM-DD' string."""
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d")
    except (ValueError, OSError, OverflowError):
        return None


# ── Dividend data per ticker ──────────────────────────────────────────────

def fetch_dividend_data(ticker: str, cfg: dict) -> dict:
    """
    Haalt alle relevante dividendinformatie op voor één ticker.
    Robuust: geeft altijd een dict terug, ook bij fouten.
    """
    shares = cfg["shares"]
    cost   = cfg["cost_basis"]

    t    = yf.Ticker(ticker)
    info = {}
    try:
        info = t.info or {}
    except Exception as e:
        logger.debug(f"  {ticker} info: {e}")

    # ── Kern dividend-metrics uit info ────────────────────────────────────
    annual_div_rate = _safe(info.get("dividendRate"))       # $/share/jaar
    div_yield       = _safe(info.get("dividendYield"))      # fractie (0.03 = 3%)
    ex_div_ts       = info.get("exDividendDate")
    payout_ratio    = _safe(info.get("payoutRatio"))
    last_div_val    = _safe(info.get("lastDividendValue"))  # laatste uitkering per share
    last_div_ts     = info.get("lastDividendDate")
    five_yr_avg     = _safe(info.get("fiveYearAvgDividendYield"))  # % (al × 100)

    # Ex-dividend datum
    ex_div_date = _unix_to_date(ex_div_ts)
    last_div_date = _unix_to_date(last_div_ts)

    # Days until next ex-dividend
    days_until_ex = None
    if ex_div_date:
        try:
            diff = (date.fromisoformat(ex_div_date) - date.today()).days
            days_until_ex = int(diff)
        except ValueError:
            pass

    # ── Berekende metrics ─────────────────────────────────────────────────
    annual_income = None
    yoc_pct       = None

    if annual_div_rate is not None and annual_div_rate > 0:
        annual_income = round(float(annual_div_rate) * shares, 2)
        if cost and cost > 0:
            yoc_pct = round(float(annual_div_rate) / cost * 100.0, 2)

    div_yield_pct = round(div_yield * 100.0, 2) if div_yield is not None else None

    # ── Historische uitkeringen (laatste 8 kwartalen) ─────────────────────
    recent_payments = []
    try:
        divs = t.dividends
        if divs is not None and not divs.empty:
            for idx, amount in divs.iloc[-8:].items():
                d_str = str(idx.date() if hasattr(idx, "date") else idx)[:10]
                recent_payments.append({
                    "date":   d_str,
                    "amount": round(float(amount), 4),
                })
            recent_payments.reverse()   # nieuwste eerst
    except Exception as e:
        logger.debug(f"  {ticker} dividends history: {e}")

    # ── Is het een dividend-betaler? ──────────────────────────────────────
    is_payer = bool(
        (annual_div_rate is not None and annual_div_rate > 0)
        or (len(recent_payments) > 0 and recent_payments[0]["amount"] > 0)
    )

    # ── Urgentie ex-dividend (voor waarschuwingen) ────────────────────────
    ex_urgency = None
    if days_until_ex is not None:
        if days_until_ex < 0:
            ex_urgency = "verlopen"
        elif days_until_ex <= 7:
            ex_urgency = "deze week"
        elif days_until_ex <= 30:
            ex_urgency = "dit maand"
        else:
            ex_urgency = "later"

    return {
        "name":                cfg["name"],
        "shares":              shares,
        "currency":            cfg["currency"],
        "is_dividend_payer":   is_payer,
        # Kern-metrics
        "annual_div_per_share": round(float(annual_div_rate), 4) if annual_div_rate else None,
        "div_yield_pct":        div_yield_pct,
        "yield_on_cost_pct":    yoc_pct,
        "annual_income_est":    annual_income,
        "payout_ratio_pct":     round(float(payout_ratio) * 100.0, 1) if payout_ratio else None,
        "five_yr_avg_yield_pct": round(float(five_yr_avg), 2) if five_yr_avg else None,
        # Ex-dividend
        "ex_dividend_date":    ex_div_date,
        "days_until_ex_div":   days_until_ex,
        "ex_urgency":          ex_urgency,
        "last_dividend_value": round(float(last_div_val), 4) if last_div_val else None,
        "last_dividend_date":  last_div_date,
        # Historisch
        "recent_payments":     recent_payments,
    }


# ── Main ──────────────────────────────────────────────────────────────────

def run() -> dict:
    logger.info("=== Agent 14: Dividend Tracker ===")

    results              = {}
    total_annual_eur     = 0.0
    upcoming_ex_divs     = []

    # EUR/USD uit snapshot voor inkomen-conversie
    eurusd = 1.10
    snap_path = DATA_DIR / "market_snapshot.json"
    if snap_path.exists():
        try:
            with open(snap_path, encoding="utf-8") as f:
                snap = json.load(f)
            eurusd = float((snap.get("macro") or {}).get("EUR/USD", {}).get("value") or 1.10)
        except Exception:
            pass

    for ticker, cfg in POSITIONS.items():
        logger.info(f"  {ticker}: dividenden ophalen…")
        try:
            data = fetch_dividend_data(ticker, cfg)
            results[ticker] = data

            # Bijdrage aan totaal jaarinkomen (EUR)
            income = data.get("annual_income_est")
            if income:
                if cfg["currency"] == "USD":
                    total_annual_eur += income / eurusd
                else:
                    total_annual_eur += income

            # Upcoming ex-dividend (komende 60 dagen)
            days = data.get("days_until_ex_div")
            if days is not None and 0 <= days <= 60:
                upcoming_ex_divs.append({
                    "ticker":        ticker,
                    "name":          cfg["name"],
                    "ex_div_date":   data["ex_dividend_date"],
                    "days_until":    days,
                    "urgency":       data["ex_urgency"],
                    "div_per_share": data.get("annual_div_per_share"),
                })

            # Logging
            if data["is_dividend_payer"]:
                yoc = data.get("yield_on_cost_pct") or "—"
                inc = f"€{income / eurusd:,.0f}" if income and cfg["currency"] == "USD" else f"€{income:,.0f}" if income else "—"
                logger.info(f"    Yield on cost: {yoc}%  |  Jaarinkomen: {inc}  |  Ex-div: {data.get('ex_dividend_date','—')}")
            else:
                logger.info(f"    Geen/minimaal dividend")

        except Exception as e:
            logger.warning(f"    {ticker}: FAILED — {e}")
            results[ticker] = {
                "name":              cfg["name"],
                "is_dividend_payer": False,
                "error":             str(e),
            }

    upcoming_ex_divs.sort(key=lambda x: x["days_until"])

    output = {
        "generated_at":           datetime.now(timezone.utc).isoformat(),
        "eurusd_used":            eurusd,
        "total_annual_income_eur": round(total_annual_eur, 2),
        "upcoming_ex_dividends":  upcoming_ex_divs,
        "dividends":              results,
    }

    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "dividends.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"Dividenden opgeslagen => {out_path}")
    logger.info(f"Totaal jaarinkomen (schatting): €{total_annual_eur:,.0f}")
    if upcoming_ex_divs:
        logger.info(f"Komende ex-div datums ({len(upcoming_ex_divs)}):")
        for u in upcoming_ex_divs:
            logger.info(f"  {u['ticker']}: {u['ex_div_date']} (over {u['days_until']} dagen)")

    return output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    result = run()
    print(f"\n{'='*60}")
    print(f"{'Ticker':<12} {'Payer':>5}  {'YoC%':>6}  {'Jaarinkomen':>12}  {'Ex-div':>12}")
    print("-" * 60)
    eurusd = result.get("eurusd_used", 1.10)
    for ticker, d in result["dividends"].items():
        if "error" in d:
            print(f"{ticker:<12} ERROR  {d['error'][:30]}")
            continue
        payer = "Ja " if d["is_dividend_payer"] else "Nee"
        yoc   = f"{d.get('yield_on_cost_pct','—')}%"
        inc   = d.get("annual_income_est")
        if inc:
            inc_str = f"€{inc/eurusd:,.0f}" if d["currency"] == "USD" else f"€{inc:,.0f}"
        else:
            inc_str = "—"
        exd = d.get("ex_dividend_date", "—")
        print(f"{ticker:<12} {payer:>5}  {yoc:>6}  {inc_str:>12}  {exd:>12}")
    print(f"\nTotaal jaarinkomen: €{result['total_annual_income_eur']:,.0f}")

"""Agent 21 — Portfolio Rendement (TWRR)
Berekent Time-Weighted Rate of Return, gecorrigeerd voor bij-/verkopen.
Vergelijkt met S&P 500 over dezelfde periode.
Output: data/performance.json
"""
import json
import logging
from datetime import datetime, date
from pathlib import Path

try:
    from config import DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import DATA_DIR

logger = logging.getLogger(__name__)


# ── Data laden ────────────────────────────────────────────────────────────

def _load_json(path: Path) -> dict:
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _parse_date(s: str) -> date | None:
    """Parst een datum string naar date object."""
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], fmt[:len(s[:19])]).date()
        except ValueError:
            continue
    # Probeer alleen datum-deel
    try:
        return datetime.fromisoformat(s[:10]).date()
    except Exception:
        return None


# ── TWRR berekening ───────────────────────────────────────────────────────

def calc_twrr(history: list[dict], transactions: list[dict]) -> dict:
    """
    Berekent TWRR voor een portfolio gegeven dagelijkse waardes en transacties.

    Methode:
    - Splits de tijdlijn op bij elke externe cashflow (koop/verkoop).
    - Bereken sub-periode returns: r = (eind - begin) / begin
    - TWRR = product van (1 + r_i) voor alle sub-perioden - 1

    history:      lijst van {"date": "YYYY-MM-DD", "value_eur": float}
    transactions: lijst van {"datetime": "...", "type": "buy/sell",
                              "shares": int, "price": float, "currency": "USD"/"EUR",
                              "cost_basis_old": float, "shares_old": int}
    """
    if not history:
        return {"twrr": None, "error": "Geen portfolio history"}

    # Sorteer history op datum
    hist = sorted(history, key=lambda x: x.get("date", ""))
    if len(hist) < 2:
        return {"twrr": None, "error": "Onvoldoende history (minimaal 2 datapunten)"}

    # Bouw set van cashflow-data (koop/verkoop)
    cf_dates: set[str] = set()
    for tx in transactions:
        d = (tx.get("datetime") or "")[:10]
        if d:
            cf_dates.add(d)

    # Sub-perioden afbakenen: begin bij start of na elke cashflow
    sub_returns = []
    period_start_value = None
    period_start_date  = None

    for i, entry in enumerate(hist):
        d   = entry.get("date", "")[:10]
        val = entry.get("value_eur")
        if val is None:
            continue

        if period_start_value is None:
            # Eerste datapunt: begin van eerste sub-periode
            period_start_value = val
            period_start_date  = d
            continue

        # Als dit een cashflow-dag is: sluit huidige sub-periode AF
        if d in cf_dates:
            if period_start_value > 0:
                r = (val - period_start_value) / period_start_value
                sub_returns.append(r)
            # Begin nieuwe sub-periode na de transactie (met nieuwe portfolio-waarde)
            period_start_value = val
            period_start_date  = d
        # Laatste punt: ook afsluiten
        elif i == len(hist) - 1:
            if period_start_value > 0:
                r = (val - period_start_value) / period_start_value
                sub_returns.append(r)

    if not sub_returns:
        # Geen sub-perioden: simpele buy-and-hold return
        start_val = hist[0].get("value_eur", 0) or 0
        end_val   = hist[-1].get("value_eur", 0) or 0
        if start_val > 0:
            twrr = (end_val - start_val) / start_val
            sub_returns = [twrr]
        else:
            return {"twrr": None, "error": "Startwaarde is 0"}

    # TWRR = product van (1 + r_i) - 1
    product = 1.0
    for r in sub_returns:
        product *= (1 + r)
    twrr = product - 1

    return {
        "twrr":       round(twrr * 100, 2),
        "twrr_factor": round(product, 4),
        "sub_periods": len(sub_returns),
        "start_date": hist[0].get("date", "")[:10],
        "end_date":   hist[-1].get("date", "")[:10],
    }


def calc_ytd(history: list[dict], transactions: list[dict]) -> dict:
    """TWRR alleen voor het huidige kalenderjaar."""
    year = datetime.now().year
    hist_ytd = [e for e in history if (e.get("date") or "").startswith(str(year))]
    tx_ytd   = [t for t in transactions if (t.get("datetime") or "").startswith(str(year))]

    # Voeg het begin van het jaar toe als startpunt (neem laatste punt van vorig jaar)
    prev_year_entries = [e for e in history if (e.get("date") or "").startswith(str(year - 1))]
    if prev_year_entries:
        jan1_entry = sorted(prev_year_entries, key=lambda x: x.get("date", ""))[-1]
        # Hernoem datum naar 01-01 van dit jaar zodat het als startpunt dient
        jan1_entry = dict(jan1_entry, date=f"{year}-01-01")
        hist_ytd   = [jan1_entry] + hist_ytd

    return calc_twrr(hist_ytd, tx_ytd)


def calc_per_year(history: list[dict], transactions: list[dict]) -> dict:
    """TWRR per kalenderjaar."""
    years_in_hist = sorted(set((e.get("date") or "")[:4] for e in history if e.get("date")))
    per_year = {}

    for yr in years_in_hist:
        hist_yr = [e for e in history if (e.get("date") or "").startswith(yr)]
        tx_yr   = [t for t in transactions if (t.get("datetime") or "").startswith(yr)]

        # Voeg eindpunt vorig jaar toe als start
        prev = str(int(yr) - 1)
        prev_entries = [e for e in history if (e.get("date") or "").startswith(prev)]
        if prev_entries:
            start_entry = sorted(prev_entries, key=lambda x: x.get("date", ""))[-1]
            start_entry = dict(start_entry, date=f"{yr}-01-01")
            hist_yr     = [start_entry] + hist_yr

        result = calc_twrr(hist_yr, tx_yr)
        per_year[yr] = result.get("twrr")

    return per_year


# ── Benchmark vergelijking ────────────────────────────────────────────────

def fetch_sp500_twrr(start_date: str, end_date: str) -> float | None:
    """Haalt S&P 500 return op over de opgegeven periode."""
    try:
        import yfinance as yf
        hist = yf.download(
            "^GSPC", start=start_date, end=end_date,
            interval="1d", auto_adjust=True, progress=False
        )
        if hist.empty:
            return None
        closes = hist["Close"].dropna()
        if len(closes) < 2:
            return None
        r = float((closes.iloc[-1] - closes.iloc[0]) / closes.iloc[0] * 100)
        return round(r, 2)
    except Exception as e:
        logger.warning(f"S&P 500 benchmark ophalen mislukt: {e}")
        return None


# ── Main ──────────────────────────────────────────────────────────────────

def run() -> dict:
    logger.info("=== Agent 21: Portfolio Rendement (TWRR) ===")

    history_data = _load_json(DATA_DIR / "portfolio_history.json")
    tx_data      = _load_json(DATA_DIR / "transactions.json")

    history      = history_data.get("history", [])
    transactions = tx_data.get("entries", [])

    if not history:
        logger.warning("Geen portfolio_history.json — TWRR kan niet worden berekend")
        result = {"error": "Geen history data", "generated_at": datetime.now().isoformat()}
        _save(result)
        return result

    # Sorteer history
    history = sorted(history, key=lambda x: x.get("date", ""))

    # ── Totaal TWRR ──────────────────────────────────────────────────────────
    total = calc_twrr(history, transactions)
    logger.info(f"  TWRR totaal: {total.get('twrr', '—')}%")

    # ── YTD ──────────────────────────────────────────────────────────────────
    ytd = calc_ytd(history, transactions)
    logger.info(f"  TWRR YTD:    {ytd.get('twrr', '—')}%")

    # ── Per jaar ─────────────────────────────────────────────────────────────
    per_year = calc_per_year(history, transactions)
    logger.info(f"  Per jaar:    {per_year}")

    # ── S&P 500 benchmark ─────────────────────────────────────────────────────
    start = total.get("start_date")
    end   = total.get("end_date")
    sp500_total = None
    if start and end:
        logger.info("  S&P 500 ophalen voor vergelijking…")
        sp500_total = fetch_sp500_twrr(start, end)

    # Alpha (eenvoudig verschil, niet risk-adjusted)
    alpha = None
    if total.get("twrr") is not None and sp500_total is not None:
        alpha = round(total["twrr"] - sp500_total, 2)

    # ── YTD S&P 500 ───────────────────────────────────────────────────────────
    year = datetime.now().year
    sp500_ytd = fetch_sp500_twrr(f"{year}-01-01", datetime.now().strftime("%Y-%m-%d"))

    result = {
        "generated_at":  datetime.now().isoformat(),
        "twrr_total":    total,
        "twrr_ytd":      ytd,
        "twrr_per_year": per_year,
        "sp500_total":   sp500_total,
        "sp500_ytd":     sp500_ytd,
        "alpha_total":   alpha,
        "alpha_ytd":     round(ytd.get("twrr", 0) - sp500_ytd, 2) if (ytd.get("twrr") is not None and sp500_ytd is not None) else None,
        "data_points":   len(history),
        "transactions_used": len(transactions),
    }

    _save(result)
    logger.info(f"  Alpha vs S&P 500: {alpha:+.2f}%" if alpha is not None else "  Alpha: —")
    return result


def _save(result: dict) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / "performance.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    logger.info(f"Performance opgeslagen → {path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    data = run()
    total = data.get("twrr_total", {})
    ytd   = data.get("twrr_ytd", {})
    print(f"\nTWRR totaal: {total.get('twrr', '—')}%  (S&P 500: {data.get('sp500_total','—')}%,  alpha: {data.get('alpha_total','—')}%)")
    print(f"TWRR YTD:    {ytd.get('twrr', '—')}%  (S&P 500: {data.get('sp500_ytd','—')}%,  alpha: {data.get('alpha_ytd','—')}%)")
    print(f"\nPer jaar:")
    for yr, r in sorted(data.get("twrr_per_year", {}).items()):
        print(f"  {yr}: {r}%")

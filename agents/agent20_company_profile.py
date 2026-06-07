"""Agent 20 — Bedrijfsprofiel
Haalt per positie een bedrijfsprofiel op: omschrijving, sector, land, medewerkers, website.
Output: data/company_profiles.json
"""
import json
import logging
from pathlib import Path

try:
    from config import POSITIONS, DATA_DIR
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, DATA_DIR

logger = logging.getLogger(__name__)


def _safe_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _fmt_marketcap(v):
    """Formatteert marktkapitalisatie als leesbare string."""
    if v is None:
        return None
    if v >= 1_000_000_000_000:
        return f"${v / 1_000_000_000_000:.1f}T"
    if v >= 1_000_000_000:
        return f"${v / 1_000_000_000:.1f}B"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.0f}M"
    return f"${v:,.0f}"


def _fmt_employees(v):
    if v is None:
        return None
    if v >= 1_000:
        return f"{v / 1_000:.0f}K"
    return str(v)


def _revenue_direction(ticker_obj) -> str:
    """Bepaalt omzetrichting: ↑ stijgend / → stabiel / ↓ dalend."""
    try:
        fin = ticker_obj.quarterly_financials
        if fin is None or fin.empty:
            return "—"
        # Zoek de 'Total Revenue' rij
        rev_row = None
        for idx in fin.index:
            if "revenue" in str(idx).lower():
                rev_row = fin.loc[idx]
                break
        if rev_row is None or len(rev_row) < 2:
            return "—"
        vals = [float(v) for v in rev_row.dropna().values[:4] if v]
        if len(vals) < 2:
            return "—"
        # Vergelijk eerste (meest recent) met tweede kwartaal
        if vals[0] > vals[1] * 1.03:
            return "↑"
        if vals[0] < vals[1] * 0.97:
            return "↓"
        return "→"
    except Exception:
        return "—"


def fetch_profile(ticker: str) -> dict:
    import yfinance as yf
    try:
        t_obj = yf.Ticker(ticker)
        info  = t_obj.info or {}

        summary   = info.get("longBusinessSummary") or ""
        sector    = info.get("sector") or ""
        industry  = info.get("industry") or ""
        country   = info.get("country") or ""
        employees = _safe_int(info.get("fullTimeEmployees"))
        website   = info.get("website") or ""
        mktcap    = info.get("marketCap")
        name      = info.get("longName") or info.get("shortName") or POSITIONS.get(ticker, {}).get("name", ticker)

        # Beschrijving inperken (max 500 tekens, maar sla hele tekst op)
        short_summary = summary[:480] + "…" if len(summary) > 480 else summary

        rev_dir = _revenue_direction(t_obj)

        return {
            "ticker":          ticker,
            "name":            name,
            "sector":          sector,
            "industry":        industry,
            "country":         country,
            "employees":       employees,
            "employees_fmt":   _fmt_employees(employees),
            "website":         website,
            "marketcap":       mktcap,
            "marketcap_fmt":   _fmt_marketcap(mktcap),
            "summary":         summary,
            "short_summary":   short_summary,
            "revenue_direction": rev_dir,
        }

    except Exception as e:
        logger.warning(f"  {ticker}: FAILED — {e}")
        return {
            "ticker":  ticker,
            "name":    POSITIONS.get(ticker, {}).get("name", ticker),
            "error":   str(e),
        }


def run() -> dict:
    logger.info("=== Agent 20: Bedrijfsprofiel ===")

    profiles = {}
    for ticker in POSITIONS:
        logger.info(f"  Profiel ophalen: {ticker}…")
        profiles[ticker] = fetch_profile(ticker)

    result = {
        "generated_at": __import__("datetime").datetime.now().isoformat(),
        "profiles":     profiles,
    }

    DATA_DIR.mkdir(exist_ok=True)
    output_path = DATA_DIR / "company_profiles.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    ok  = sum(1 for p in profiles.values() if "error" not in p)
    logger.info(f"Profielen opgehaald: {ok}/{len(profiles)} succesvol → {output_path}")
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    data = run()
    for t, p in data["profiles"].items():
        if "error" in p:
            print(f"{t}: FOUT — {p['error']}")
        else:
            print(f"{t}: {p['name']} | {p['sector']} | {p['country']} | {p['marketcap_fmt']} | Omzet: {p['revenue_direction']}")

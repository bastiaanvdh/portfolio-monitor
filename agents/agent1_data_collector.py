"""Agent 1 — Data Collector
Haalt koersen, macro-data en nieuws op. Output: data/market_snapshot.json
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

# Allow running standalone or as module
try:
    from config import POSITIONS, MACRO_TICKERS, NEWS_API_KEY, DATA_DIR
    from config import NEWS_POSITIVE_KEYWORDS, NEWS_NEGATIVE_KEYWORDS
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import POSITIONS, MACRO_TICKERS, NEWS_API_KEY, DATA_DIR
    from config import NEWS_POSITIVE_KEYWORDS, NEWS_NEGATIVE_KEYWORDS

logger = logging.getLogger(__name__)


# ── Helpers ────────────────────────────────────────────────────────────────

def _safe_float(val, fallback=None):
    try:
        return float(val)
    except (TypeError, ValueError):
        return fallback


def _pct_change(current, prev):
    if prev and prev != 0:
        return round((current - prev) / abs(prev) * 100, 2)
    return None


# ── Koersen ───────────────────────────────────────────────────────────────

def fetch_positions() -> dict:
    tickers = list(POSITIONS.keys())
    logger.info(f"Fetching {len(tickers)} position tickers…")

    data = yf.download(
        tickers,
        period="2d",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
    )

    result = {}
    for ticker, cfg in POSITIONS.items():
        try:
            if len(tickers) == 1:
                close_series = data["Close"]
            else:
                close_series = data[ticker]["Close"]

            closes = close_series.dropna()
            if len(closes) == 0:
                raise ValueError("No data")

            current = _safe_float(closes.iloc[-1])
            prev    = _safe_float(closes.iloc[-2]) if len(closes) >= 2 else None
            day_chg = _pct_change(current, prev)

            shares     = cfg["shares"]
            cost_basis = cfg["cost_basis"]
            value      = round(current * shares, 2)
            gain_pct   = _pct_change(current, cost_basis)
            gain_abs   = round((current - cost_basis) * shares, 2)

            result[ticker] = {
                "name":        cfg["name"],
                "currency":    cfg["currency"],
                "shares":      shares,
                "cost_basis":  cost_basis,
                "price":       round(current, 4),
                "prev_close":  round(prev, 4) if prev else None,
                "day_change_pct": day_chg,
                "value":       value,
                "gain_pct":    gain_pct,
                "gain_abs":    gain_abs,
                "data_ok":     True,
            }
            logger.info(f"  {ticker}: {current:.2f} ({day_chg:+.2f}%)" if day_chg else f"  {ticker}: {current:.2f}")

        except Exception as e:
            logger.warning(f"  {ticker}: FAILED — {e}")
            result[ticker] = {"name": cfg["name"], "error": str(e), "data_ok": False}

    return result


# ── Macro ─────────────────────────────────────────────────────────────────

def fetch_macro() -> dict:
    logger.info("Fetching macro data…")
    result = {}

    for label, yticker in MACRO_TICKERS.items():
        try:
            ticker_obj = yf.Ticker(yticker)
            hist = ticker_obj.history(period="5d", interval="1d", auto_adjust=True)
            closes = hist["Close"].dropna()
            if len(closes) == 0:
                raise ValueError("No data")

            current = _safe_float(closes.iloc[-1])
            prev    = _safe_float(closes.iloc[-2]) if len(closes) >= 2 else None
            day_chg = _pct_change(current, prev)

            result[label] = {
                "value":          round(current, 4),
                "prev":           round(prev, 4) if prev else None,
                "day_change_pct": day_chg,
            }
            logger.info(f"  {label}: {current:.2f}")

        except Exception as e:
            logger.warning(f"  {label}: FAILED — {e}")
            result[label] = {"error": str(e)}

    return result


# ── Nieuws ────────────────────────────────────────────────────────────────

def fetch_news_newsapi(query: str, max_articles: int = 3) -> list[dict]:
    """Haalt nieuws op via NewsAPI. Vereist NEWS_API_KEY."""
    if not NEWS_API_KEY:
        return []

    import urllib.request
    import urllib.parse

    url = (
        "https://newsapi.org/v2/everything?"
        + urllib.parse.urlencode({
            "q":        query,
            "language": "en",
            "sortBy":   "publishedAt",
            "pageSize": max_articles,
            "apiKey":   NEWS_API_KEY,
        })
    )
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            payload = json.loads(resp.read())
        articles = payload.get("articles", [])
        return [
            {
                "title":       a.get("title", ""),
                "source":      a.get("source", {}).get("name", ""),
                "published_at": a.get("publishedAt", ""),
                "url":         a.get("url", ""),
            }
            for a in articles[:max_articles]
        ]
    except Exception as e:
        logger.warning(f"  NewsAPI '{query}': {e}")
        return []


def fetch_news_rss(ticker: str, name: str, max_articles: int = 3) -> list[dict]:
    """Fallback: Google News RSS feed voor ticker of bedrijfsnaam."""
    import urllib.request
    import urllib.parse
    import xml.etree.ElementTree as ET

    query = urllib.parse.quote(f"{name} stock")
    url   = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            root = ET.fromstring(resp.read())

        items = root.findall(".//item")[:max_articles]
        return [
            {
                "title":        item.findtext("title", ""),
                "source":       item.findtext("source", "Google News"),
                "published_at": item.findtext("pubDate", ""),
                "url":          item.findtext("link", ""),
            }
            for item in items
        ]
    except Exception as e:
        logger.warning(f"  RSS {ticker}: {e}")
        return []


def score_sentiment(title: str) -> str:
    """Scoort een nieuwskop als positief/negatief/neutraal op basis van keywords."""
    t = title.lower()
    pos = sum(1 for kw in NEWS_POSITIVE_KEYWORDS if kw in t)
    neg = sum(1 for kw in NEWS_NEGATIVE_KEYWORDS if kw in t)
    if pos > neg:   return "positief"
    if neg > pos:   return "negatief"
    return "neutraal"


def fetch_all_news(positions: dict) -> dict:
    logger.info("Fetching news…")
    news = {}
    for ticker, data in positions.items():
        if "error" in data:
            continue
        name = data.get("name", ticker)
        # Probeer NewsAPI eerst, daarna RSS als fallback
        articles = fetch_news_newsapi(f"{name} stock", max_articles=3)
        if not articles:
            articles = fetch_news_rss(ticker, name)
        for a in articles:
            a["sentiment"] = score_sentiment(a.get("title", ""))
        news[ticker] = articles
        logger.info(f"  {ticker}: {len(articles)} articles")
    return news


# ── Portefeuillewaarde ────────────────────────────────────────────────────

def calc_portfolio_summary(positions: dict, eurusd: float) -> dict:
    total_value_eur = 0.0
    total_cost_eur  = 0.0

    for ticker, p in positions.items():
        if "error" in p or "price" not in p:
            continue
        if p["currency"] == "USD":
            val_eur  = p["value"] / eurusd
            cost_eur = p["cost_basis"] * p["shares"] / eurusd
        else:
            val_eur  = p["value"]
            cost_eur = p["cost_basis"] * p["shares"]
        total_value_eur += val_eur
        total_cost_eur  += cost_eur

    gain_eur = total_value_eur - total_cost_eur
    gain_pct = _pct_change(total_value_eur, total_cost_eur)

    return {
        "total_value_eur": round(total_value_eur, 2),
        "total_cost_eur":  round(total_cost_eur, 2),
        "total_gain_eur":  round(gain_eur, 2),
        "total_gain_pct":  gain_pct,
    }


# ── Main entry point ──────────────────────────────────────────────────────

def run() -> dict:
    logger.info("=== Agent 1: Data Collector ===")

    positions = fetch_positions()
    macro     = fetch_macro()

    eurusd = macro.get("EUR/USD", {}).get("value", 1.08)
    summary = calc_portfolio_summary(positions, eurusd)

    news = fetch_all_news(positions)

    # ── Data kwaliteitscheck ─────────────────────────────────────────────────
    total_tickers  = len(positions)
    ok_tickers     = [t for t, p in positions.items() if p.get("data_ok", False)]
    failed_tickers = [t for t, p in positions.items() if not p.get("data_ok", True)]
    data_quality = {
        "fetched_at":      datetime.now().strftime("%d-%m-%Y %H:%M"),
        "total":           total_tickers,
        "ok":              len(ok_tickers),
        "failed":          len(failed_tickers),
        "failed_tickers":  failed_tickers,
        "all_ok":          len(failed_tickers) == 0,
    }

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_quality": data_quality,
        "summary":      summary,
        "positions":    positions,
        "macro":        macro,
        "news":         news,
    }
    if failed_tickers:
        logger.warning(f"Data kwaliteit: {len(failed_tickers)} ticker(s) mislukt: {', '.join(failed_tickers)}")

    # Sla op als JSON
    DATA_DIR.mkdir(exist_ok=True)
    output_path = DATA_DIR / "market_snapshot.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)

    logger.info(f"Snapshot saved → {output_path}")
    logger.info(f"Portfolio value: €{summary['total_value_eur']:,.0f} ({summary['total_gain_pct']:+.1f}%)")
    return snapshot


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    snapshot = run()
    print(f"\nPortfoliowaarde: €{snapshot['summary']['total_value_eur']:,.0f}")
    print(f"Totaal rendement: {snapshot['summary']['total_gain_pct']:+.1f}%")

"""Portfolio Monitor — Voorbeeldconfiguratie
Kopieer dit bestand naar config.py en pas de waarden aan naar jouw portfolio.

  cp config.example.py config.py   (Linux/macOS)
  copy config.example.py config.py (Windows)

config.py staat in .gitignore zodat je eigen financiële data nooit
per ongeluk in een commit belandt.
"""
import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
CONTEXT_FILE = BASE_DIR.parent / "portfolio_context.md"

# ── Eigenaar (verschijnt in dashboard / rapporten) ─────────────────────────
# Overschrijfbaar via omgevingsvariabele PORTFOLIO_OWNER_NAME
OWNER_NAME = os.getenv("PORTFOLIO_OWNER_NAME", "Mijn Portfolio")

# ── Portfolio posities ─────────────────────────────────────────────────────
# Pas aan: voeg eigen tickers toe, verwijder wat je niet hebt.
# currency: "USD" of "EUR"  |  cost_basis: gemiddelde aankoopprijs per aandeel
POSITIONS = {
    "NVDA":  {"shares": 50,  "cost_basis": 120.00, "currency": "USD", "name": "NVIDIA"},
    "MSFT":  {"shares": 30,  "cost_basis": 280.00, "currency": "USD", "name": "Microsoft"},
    "ASML":  {"shares": 10,  "cost_basis": 600.00, "currency": "EUR", "name": "ASML"},
    "V":     {"shares": 25,  "cost_basis": 220.00, "currency": "USD", "name": "Visa"},
    "CW":    {"shares": 5,   "cost_basis": 550.00, "currency": "USD", "name": "Curtiss-Wright"},
}

# ── Alert zones (dip-koopzones per positie) ───────────────────────────────
# Pas aan: stel zones in op 8–15% onder je instapprijs of technisch niveau.
ALERT_ZONES = {
    "NVDA":  {"low": 105.0,  "high": 112.0,  "action": "Bijkopen"},
    "MSFT":  {"low": 250.0,  "high": 260.0,  "action": "Bijkopen"},
    "ASML":  {"low": 540.0,  "high": 560.0,  "action": "Bijkopen"},
    "V":     {"low": 195.0,  "high": 205.0,  "action": "Bijkopen"},
    "CW":    {"low": 490.0,  "high": 510.0,  "action": "Bijkopen"},
}

# ── Macro tickers ──────────────────────────────────────────────────────────
MACRO_TICKERS = {
    "EUR/USD":  "EURUSD=X",
    "WTI Olie": "CL=F",
    "VIX":      "^VIX",
    "S&P 500":  "^GSPC",
    "Nasdaq":   "^IXIC",
    "AEX":      "^AEX",
}

# ── API keys (via omgevingsvariabelen — nooit hardcoden) ──────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
NEWS_API_KEY      = os.getenv("NEWS_API_KEY", "")

# Email (optioneel — laat leeg als je geen e-mail notificaties wilt)
EMAIL_SENDER    = os.getenv("EMAIL_SENDER", "")
EMAIL_PASSWORD  = os.getenv("EMAIL_PASSWORD", "")
EMAIL_RECIPIENT = os.getenv("EMAIL_RECIPIENT", "")
SMTP_HOST       = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT       = int(os.getenv("SMTP_PORT", "587"))

# ── Briefing schedule ─────────────────────────────────────────────────────
BRIEFING_TIME = "08:30"  # dagelijks, gebruikt door py main.py schedule

# ── Thesis exitregels per positie (voor de thermometer) ──────────────────
# Voeg voor elke positie in POSITIONS een set regels toe.
# metric = naam uit fetch_fundamentals(), op = operator, threshold = grens, weight = 1–3
THESIS_RULES = {
    "NVDA": [
        {"metric": "gross_margin_pct",   "op": ">=", "threshold": 60, "label": "Brutomarge ≥60%",        "weight": 2},
        {"metric": "revenue_growth_pct", "op": ">=", "threshold": 15, "label": "Omzetgroei ≥15% YoY",    "weight": 3},
        {"metric": "operating_margin",   "op": ">=", "threshold": 25, "label": "Operationele marge ≥25%","weight": 2},
        {"metric": "pe_ratio",           "op": "<=", "threshold": 60, "label": "P/E ≤60",                "weight": 1},
    ],
    "MSFT": [
        {"metric": "gross_margin_pct",   "op": ">=", "threshold": 65, "label": "Brutomarge ≥65%",        "weight": 2},
        {"metric": "revenue_growth_pct", "op": ">=", "threshold": 10, "label": "Omzetgroei ≥10% YoY",    "weight": 3},
        {"metric": "operating_margin",   "op": ">=", "threshold": 35, "label": "Operationele marge ≥35%","weight": 2},
        {"metric": "pe_ratio",           "op": "<=", "threshold": 40, "label": "P/E ≤40",                "weight": 1},
    ],
    "ASML": [
        {"metric": "gross_margin_pct",   "op": ">=", "threshold": 50, "label": "Brutomarge ≥50%",        "weight": 3},
        {"metric": "revenue_growth_pct", "op": ">=", "threshold": 10, "label": "Omzetgroei ≥10% YoY",    "weight": 2},
        {"metric": "operating_margin",   "op": ">=", "threshold": 30, "label": "Operationele marge ≥30%","weight": 2},
        {"metric": "pe_ratio",           "op": "<=", "threshold": 35, "label": "P/E ≤35",                "weight": 1},
    ],
    "V": [
        {"metric": "gross_margin_pct",   "op": ">=", "threshold": 75, "label": "Brutomarge ≥75%",        "weight": 2},
        {"metric": "net_margin",         "op": ">=", "threshold": 45, "label": "Nettomarge ≥45%",        "weight": 3},
        {"metric": "revenue_growth_pct", "op": ">=", "threshold": 8,  "label": "Omzetgroei ≥8% YoY",     "weight": 2},
        {"metric": "return_on_equity",   "op": ">=", "threshold": 30, "label": "ROE ≥30%",               "weight": 1},
    ],
    "CW": [
        {"metric": "gross_margin_pct",   "op": ">=", "threshold": 35, "label": "Brutomarge ≥35%",        "weight": 2},
        {"metric": "revenue_growth_pct", "op": ">=", "threshold": 8,  "label": "Omzetgroei ≥8% YoY",     "weight": 2},
        {"metric": "operating_margin",   "op": ">=", "threshold": 15, "label": "Operationele marge ≥15%","weight": 2},
        {"metric": "pe_ratio",           "op": "<=", "threshold": 30, "label": "P/E ≤30",                "weight": 1},
    ],
}

# ── Koersdoelen (3–5 jaar horizon) ────────────────────────────────────────
PRICE_TARGETS = {
    "NVDA":  {"bear": 100, "base": 200, "bull": 350},
    "MSFT":  {"bear": 250, "base": 400, "bull": 550},
    "ASML":  {"bear": 500, "base": 900, "bull": 1300},
    "V":     {"bear": 200, "base": 320, "bull": 450},
    "CW":    {"bear": 500, "base": 800, "bull": 1100},
}

# ── Peer vergelijking (Agent 8) ───────────────────────────────────────────
PEER_MAP = {
    "NVDA":  ["AMD", "INTC", "QCOM"],
    "MSFT":  ["GOOGL", "AAPL", "META"],
    "ASML":  ["LRCX", "AMAT", "KLAC"],
    "V":     ["MA", "AXP", "PYPL"],
    "CW":    ["HII", "TXT", "HEI"],
}

# Metrics voor peer vergelijking: {intern_label: (yf_key, weergave_label, richting)}
PEER_METRICS = {
    "pe_ratio":         ("trailingPE",         "P/E (TTM)",    "lager"),
    "forward_pe":       ("forwardPE",          "Forward P/E",  "lager"),
    "gross_margin":     ("grossMargins",       "Brutomarge %", "hoger"),
    "operating_margin": ("operatingMargins",   "Op. marge %",  "hoger"),
    "revenue_growth":   ("revenueGrowth",      "Omzetgroei %", "hoger"),
    "return_on_equity": ("returnOnEquity",     "ROE %",        "hoger"),
    "ev_to_ebitda":     ("enterpriseToEbitda", "EV/EBITDA",    "lager"),
}

PEER_METRIC_WEIGHTS = {
    "pe_ratio": 1, "forward_pe": 2, "gross_margin": 3,
    "operating_margin": 3, "revenue_growth": 3, "return_on_equity": 2, "ev_to_ebitda": 2,
}

# ── Waardering (Agent 9) ──────────────────────────────────────────────────
# Conservatieve sector P/E voor Model A (forward EPS × sector P/E)
SECTOR_PE = {
    "NVDA":  35,
    "MSFT":  30,
    "ASML":  30,
    "V":     30,
    "CW":    25,
}

# ── Macro scenario's (Agent 11) ───────────────────────────────────────────
SCENARIOS = {
    "Recessievrees": {
        "emoji": "📉",
        "S&P 500":  -25.0,
        "VIX":      +60.0,
        "EUR/USD":  -5.0,
        "WTI Olie": -30.0,
    },
    "Dollar Rally": {
        "emoji": "💵",
        "EUR/USD":  -10.0,
        "S&P 500":  -8.0,
        "VIX":      +20.0,
        "WTI Olie": +5.0,
    },
    "Inflatiegolf": {
        "emoji": "🔥",
        "WTI Olie": +40.0,
        "S&P 500":  -12.0,
        "VIX":      +15.0,
        "EUR/USD":  +3.0,
    },
    "Zachte Landing": {
        "emoji": "🌤️",
        "S&P 500":  +15.0,
        "VIX":      -30.0,
        "EUR/USD":  +2.0,
        "WTI Olie": +10.0,
    },
    "Tarieven-escalatie": {
        "emoji": "⚡",
        "VIX":      +40.0,
        "S&P 500":  -20.0,
        "EUR/USD":  -8.0,
        "WTI Olie": -15.0,
    },
}

# ── Watchlist (Agent 12) ──────────────────────────────────────────────────
# Namen die doorgelicht worden via de Kluis-code screener.
# Voeg hier namen toe of gebruik: py main.py add-watch TICKER "Naam" Sector PEER1 PEER2
# entry (optioneel): instap-criteria — als score én prijs voldoen, verschijnt een alert
WATCHLIST = {
    "FTNT":  {"name": "Fortinet",    "sector": "Cybersecurity",  "peers": ["CRWD", "PANW"],
              "entry": {"max_price": 90.0, "min_score": 70, "target_weight_pct": 4.0}},
    "NOW":   {"name": "ServiceNow",  "sector": "Software",       "peers": ["CRM", "WDAY"],
              "entry": {"max_price": 800.0, "min_score": 72, "target_weight_pct": 5.0}},
    "GOOGL": {"name": "Alphabet",    "sector": "Mega-cap Tech",  "peers": ["META", "MSFT"],
              "entry": {"max_price": 160.0, "min_score": 75, "target_weight_pct": 5.0}},
    "AXON":  {"name": "Axon Enterprise", "sector": "Tech Hardware", "peers": ["MSI", "TRMB"]},
    "PLTR":  {"name": "Palantir",    "sector": "Software",       "peers": ["SNOW", "MDB"]},
}

# ── Nieuws sentiment keywords ─────────────────────────────────────────────
NEWS_POSITIVE_KEYWORDS = [
    "beat", "beats", "topped", "exceeded", "raised guidance", "upgraded", "upgrade",
    "record revenue", "record earnings", "buyback", "dividend increase", "strong results",
    "outperform", "expansion", "wins contract", "awarded", "better than expected",
    "raised outlook", "price target raised", "accelerating growth", "blowout",
]
NEWS_NEGATIVE_KEYWORDS = [
    "miss", "misses", "missed", "lowered guidance", "downgraded", "downgrade",
    "investigation", "lawsuit", "layoffs", "profit warning", "below expectations",
    "guidance cut", "disappoints", "disappointing", "declining", "net loss",
    "recalled", "penalty", "worse than expected", "regulatory scrutiny", "selloff",
    "cuts jobs", "charges", "write-down",
]

# ── Sectorindeling (Agent 17) ─────────────────────────────────────────────
SECTOR_MAP = {
    "NVDA":  "Semiconductors",
    "MSFT":  "Software",
    "ASML":  "Semiconductors",
    "V":     "Financial Services",
    "CW":    "Defense & Aerospace",
}

# ── Benchmarks (Agent 13) ─────────────────────────────────────────────────
BENCHMARKS = {
    "S&P 500":    "^GSPC",
    "MSCI World": "IWDA.AS",
    "AEX":        "^AEX",
    "Nasdaq":     "^IXIC",
}

# ── Doelgewichten rebalancing (Agent 15) ──────────────────────────────────
# Som moet 1.00 zijn. Pas aan naar eigen strategie.
TARGET_WEIGHTS = {
    "NVDA":  0.25,
    "MSFT":  0.25,
    "ASML":  0.20,
    "V":     0.15,
    "CW":    0.15,
}

# ── Generieke kluis-code checklist voor watchlist-namen ───────────────────
GENERIC_THESIS_CHECKS = [
    {"metric": "gross_margin_pct",   "op": ">=", "threshold": 30,  "label": "Brutomarge ≥30%",          "weight": 3},
    {"metric": "revenue_growth_pct", "op": ">=", "threshold": 8,   "label": "Omzetgroei ≥8% YoY",       "weight": 3},
    {"metric": "operating_margin",   "op": ">=", "threshold": 10,  "label": "Op. marge ≥10%",           "weight": 2},
    {"metric": "return_on_equity",   "op": ">=", "threshold": 10,  "label": "ROE ≥10%",                 "weight": 2},
    {"metric": "current_ratio",      "op": ">=", "threshold": 1.0, "label": "Current ratio ≥1",         "weight": 1},
    {"metric": "free_cashflow",      "op": ">=", "threshold": 0,   "label": "Positieve vrije kasstroom","weight": 2},
    {"metric": "debt_to_equity",     "op": "<=", "threshold": 150, "label": "Schuldratio ≤150%",        "weight": 1},
]

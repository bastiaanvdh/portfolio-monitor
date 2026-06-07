# Portfolio Monitor

Een zelfstandig, lokaal portfolio-monitoringsysteem gebouwd in Python. Geen externe AI-API, geen abonnement, geen clouddienst — alles draait op je eigen machine via een interactief lokaal dashboard.

---

## Wat is dit?

Een **19-agent Python pipeline** die elke dag (of op verzoek) je beleggingsportefeuille analyseert vanuit meerdere invalshoeken: van dagelijkse koersen en alerts tot macro-correlaties, scenario-analyse, peer-vergelijking, dividendtracking en Box 3-schatting. Output is een interactief HTML-dashboard op `http://localhost:8765`.

Gebouwd voor een particuliere langetermijnbelegger. Geen day trading, geen order-management — puur analyse en monitoring.

---

## Features

| Agent | Functie | Output |
|---|---|---|
| 1 — Data Collector | Koersen, macro, nieuws (Google News RSS) | `data/market_snapshot.json` |
| 2 — Alert Checker | Prijszone-alerts (dip-koopzones) | `data/alerts.json` |
| 3 — Dagbriefing | HTML-briefing met samenvatting | `output/briefing_*.html` |
| 4 — Notifier | Browser openen, e-mail (optioneel), Windows toast | — |
| 5 — Thesis Thermometer | Gewogen fundamentele score per positie (0–100) | `data/thesis_scores.json` |
| 6 — Earnings Kalender | Aankomende earnings, historische beat-analyse | `data/earnings_calendar.json` |
| 7 — Dashboard | Interactief 16-tabs Chart.js dashboard | `output/dashboard.html` |
| 8 — Peer Vergelijking | Portfolio vs sectorgenoten op 7 metrics | `data/peer_comparison.json` |
| 9 — Waardeschatting | Fair value via Forward EPS × P/E + PEG-1 model | `data/valuation.json` |
| 10 — Macro Correlatie | Pearson correlatie + portfolio beta (numpy OLS) | `data/macro_correlation.json` |
| 11 — Scenario Analyse | Impact van 5 macro-shockscenario's | `data/scenario_analysis.json` |
| 12 — Watchlist Screener | Kluis-code doorlichting van kandidaat-namen | `output/watchlist/*.html` |
| 13 — Benchmark | Portfolio vs S&P 500 / MSCI World / AEX + alpha | `data/benchmark.json` |
| 14 — Dividenden | Yield on cost, jaarinkomen, ex-div tracking | `data/dividends.json` |
| 15 — Fiscaal + Rebalancing | Kostprijs, ongerealiseerde winst, Box 3, rebalancing | `data/fiscal.json` |
| 16 — Dashboard Server | Lokale HTTP-server met interactieve formulieren | `http://localhost:8765` |
| 17 — Sector Analyse | Sector-concentratie, sector HHI, sector returns | `data/sector_analysis.json` |
| 18 — Kwartaalrapport | Investor letter: Q-performance, thesis, transacties | `output/reports/*.html` |
| 19 — Valuta Blootstelling | USD/EUR-splitsen, gevoeligheidstabel EUR/USD | `data/currency.json` |
| 20 — Bedrijfsprofiel | Omschrijving, sector, marktcap, omzetrichting | `data/company_profiles.json` |
| 21 — Portfolio Rendement | TWRR gecorrigeerd voor aankopen/verkopen, alpha vs S&P 500 | `data/performance.json` |

---

## Architectuur

```
main.py  (orchestrator + CLI)
    │
    ├── Agent 1  →  market_snapshot.json
    ├── Agent 2  →  alerts.json
    ├── Agent 3  →  briefing HTML
    ├── Agents 5–6  →  thesis / earnings
    ├── Agents 8–11  →  peers / valuation / correlation / scenarios
    ├── Agents 13–15, 17, 19  →  benchmark / dividends / fiscal / sector / currency
    └── Agent 7  →  dashboard.html  ←  Agent 16 (HTTP server)

config.py  →  POSITIONS, THESIS_RULES, ALERT_ZONES, WATCHLIST, ...
data/      →  JSON tussenopslag (portfolio_history.json groeit dagelijks bij)
output/    →  HTML rapporten
```

Elke agent is zelfstandig uitvoerbaar (`py agents/agent5_thesis_checker.py`) én te combineren via de pipeline.

---

## Setup

### Vereisten

- Python 3.12+
- Windows (bat-bestanden) of aanpasbaar voor Linux/macOS

### Installatie

```bash
git clone https://github.com/jouw-naam/portfolio-monitor.git
cd portfolio-monitor
pip install -r requirements.txt
```

### Configuratie

```bash
# Windows
copy config.example.py config.py

# Linux/macOS
cp config.example.py config.py
```

Open `config.py` en pas aan:
- `POSITIONS` — jouw tickers, aantallen, kostprijzen
- `ALERT_ZONES` — dip-koopzones per positie
- `THESIS_RULES` — fundamentele exitcriteria per positie
- `OWNER_NAME` — jouw naam in dashboard/rapporten (of via `PORTFOLIO_OWNER_NAME` env var)

### Eerste run

```bash
py main.py run
```

Dit haalt koersen en macro-data op, controleert alerts en opent het dashboard in de browser.

---

## Commando's

| Commando | Beschrijving | Duur |
|---|---|---|
| `py main.py run` | Snelle dagelijkse run: data + alerts + dashboard | ~10s |
| `py main.py serve` | Volledige pipeline + interactieve server (Ctrl+C om te stoppen) | ~2 min |
| `py main.py extended` | Alle 19 agents, statisch dashboard | ~2 min |
| `py main.py alerts-only` | Alleen alert check, geen HTML | ~5s |
| `py main.py thesis` | Thesis thermometer per positie | ~30s |
| `py main.py peers` | Peer vergelijking | ~45s |
| `py main.py valuation` | Fair value + margin of safety | ~20s |
| `py main.py correlation` | Macro correlaties + betas | ~15s |
| `py main.py scenarios` | Scenario impact berekenen | <2s |
| `py main.py benchmark` | Portfolio vs benchmark + alpha | ~20s |
| `py main.py dividends` | Dividend tracker | ~30s |
| `py main.py fiscal` | Kostprijs + Box 3 + rebalancing | ~5s |
| `py main.py currency` | EUR/USD blootstelling + gevoeligheidstabel | ~5s |
| `py main.py sectors` | Sectorconcentratie | ~5s |
| `py main.py watchlist` | Doorlicht alle watchlist-namen (~3 min) | ~3 min |
| `py main.py screen TICKER` | Doorlicht één naam direct | ~30s |
| `py main.py add-watch TICKER "Naam" Sector PEER1 PEER2` | Naam toevoegen aan watchlist | direct |
| `py main.py report` | Kwartaalrapport huidig kwartaal | ~2s |
| `py main.py report Q2-2026` | Kwartaalrapport specifiek kwartaal | ~2s |
| `py main.py profile` | Bedrijfsprofiel per positie ophalen | ~20s |
| `py main.py performance` | TWRR rendement + alpha vs S&P 500 | ~15s |
| `py main.py note-ticker NVDA "tekst"` | Per-positie notitie opslaan | direct |
| `py main.py note "tekst"` | Journaalnotitie opslaan | direct |
| `py main.py buy TICKER SHARES PRICE` | Aankoop registreren (past config.py aan) | direct |
| `py main.py sell TICKER SHARES PRICE` | Verkoop registreren | direct |
| `py main.py gains` | Gerealiseerde winst/verlies huidig jaar | direct |
| `py main.py schedule` | Dagelijkse scheduler starten (08:30) | — |

### Interactief dashboard via server

```bash
py main.py serve
```

Opent `http://localhost:8765`. Zolang het terminalvenster open blijft kan je via de **Watchlist-tab**:
- Namen toevoegen (formulier: ticker, naam, sector, peers, instap-criteria)
- Namen verwijderen (dropdown)
- Namen direct doorlichten (achtergrond, ~30 sec)

---

## Tech stack

| Component | Gebruik |
|---|---|
| `yfinance` | Marktdata, fundamentals, earnings, dividenden |
| `numpy` | Correlatiematrix (Pearson), OLS beta-regressie |
| `Chart.js` (CDN) | Interactieve grafieken in dashboard |
| `http.server` (stdlib) | Lokale HTTP-server voor interactief dashboard |
| `schedule` (optioneel) | Dagelijkse scheduler |
| `smtplib` (stdlib) | E-mail notificaties (optioneel) |

Geen database, geen Docker, geen cloud. JSON-bestanden in `data/` fungeren als tussenopslag.

---

## Dashboard tabs

Het dashboard (`http://localhost:8765` of `output/dashboard.html`) heeft 18 tabs in 4 groepen:

**Analyse:** Overzicht · Grafieken · Thesis · Profiel · Rendement
**Kansen:** Watchlist · Waardering · Earnings · Benchmark · Peers
**Risico:** Correlaties · Scenario's · Sectoren · Valuta
**Beheer:** Dividenden · Fiscaal · Journaal · Nieuws

---

## Watchlist — namen toevoegen

**Via dashboard** (aanbevolen): open `Volledig Dashboard.bat` → Watchlist-tab → formulier.

**Via terminal:**
```bash
py main.py add-watch RXRX "Recursion Pharma" Biotech BMY PFE
py main.py screen RXRX
```

Dynamisch toegevoegde namen worden opgeslagen in `data/watchlist_extra.json` (staat in `.gitignore`).

---

## Privacynotitie

`config.py` staat in `.gitignore`. Je eigen kostprijzen, portefeuilleomvang en alert-zones worden nooit meegenomen in git commits. Gebruik `config.example.py` als startpunt.

---

## Licentie

MIT

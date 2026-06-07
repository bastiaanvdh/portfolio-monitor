# Portfolio Monitor — Updatelog

---

## v5.2 — 7 juni 2026
**Bedrijfsprofiel, Analist Consensus, Data Freshness, Positie-Notities, TWRR, Tab-groepering**

### Nieuwe agents
- **Agent 20 — Bedrijfsprofiel** (`agents/agent20_company_profile.py`)
  - Per positie: bedrijfsomschrijving (longBusinessSummary), sector, industrie, land, marktcap, medewerkers, website
  - Omzetrichting (↑/→/↓) op basis van laatste 4 kwartalen quarterly_financials
  - Output: `data/company_profiles.json`
  - CLI: `py main.py profile`

- **Agent 21 — Portfolio Rendement TWRR** (`agents/agent21_performance.py`)
  - Time-Weighted Rate of Return — gecorrigeerd voor aankopen/verkopen
  - Berekeningen: TWRR totaal, TWRR YTD, TWRR per kalenderjaar
  - Vergelijking met S&P 500 over exact dezelfde periode, alpha berekening
  - Output: `data/performance.json`
  - CLI: `py main.py performance`

### Dashboard uitbreidingen
- **Freshness-balk** — persistente statusbalk boven alle tabs: datumstempel + "8/8 posities ✓" of waarschuwing bij mislukte tickers
- **Profiel-tab** — nieuwe tab in Analyse-groep: bedrijfskaarten met collapsible omschrijvingen
- **Rendement-tab** — nieuwe tab in Analyse-groep: TWRR KPI-grid, alpha, per-jaar tabel
- **Analist consensus** — uitbreiding van Waardering-tab: target (mean/laag/hoog), buy/hold/sell, aantal analisten
- **Per-positie notities** — sectie in Thesis-tab: gele notitiekaartjes per positie, bewerkbaar via formulier (server-modus) of terminal

### Tab-groepering (UX)
- 18 tabs gegroepeerd in 4 categorieën: **Analyse** / **Kansen** / **Risico** / **Beheer**
- Groep-balk boven de tab-balk; klikken filtert de zichtbare tabs
- Actieve groep onthouden via `localStorage` (blijft na herlaad)

### Overige wijzigingen
- `agents/agent1_data_collector.py`: `data_ok` vlag per ticker + `data_quality` blok in snapshot
- `agents/agent9_valuation.py`: analist-velden toegevoegd aan `fetch_valuation_inputs()` output
- `agents/dashboard_server.py`: `POST /update-note` endpoint voor per-positie notities
- `main.py`: `note-ticker`, `profile`, `performance` commando's; agent 20+21 in extended/serve pipeline

### Nieuw commando
| Commando | Beschrijving |
|---|---|
| `py main.py profile` | Bedrijfsprofiel per positie ophalen |
| `py main.py performance` | TWRR portfolio-rendement berekenen |
| `py main.py note-ticker NVDA "tekst"` | Per-positie notitie opslaan |

---

## v5.1 — 6 juni 2026
**Interactieve dashboard-server + Watchlist beheer in de UI**

### Toegevoegd
- **`agents/dashboard_server.py`** — lokale HTTP server op `http://localhost:8765`
  - Serveert dashboard als webpagina (dynamisch, niet als statisch bestand)
  - `POST /add-watch` — naam toevoegen aan watchlist_extra.json + dashboard herbouwen
  - `POST /remove-watch` — naam verwijderen + dashboard herbouwen
  - `POST /screen-watch` — doorlichting triggeren op achtergrond (~30 sec)
  - Flash-banner na elke actie (bevestiging of foutmelding)
  - Poort-conflict detectie: probeert 8765–8774

- **Watchlist-tab: formulieren** (geen terminal meer nodig)
  - Formulier: Ticker, Naam, Sector, Peers + optionele instap-criteria (max koers, min score, doelgewicht)
  - Verwijder-dropdown: selecteer en verwijder met één klik
  - "Direct doorlichten" knop: één klik → achtergrond screener → dashboard herlaadt
  - JavaScript-detectie: als dashboard als statisch bestand geopend → formulieren tonen uitleg

- **`py main.py serve`** — pipeline draaien + server starten + browser openen + server draaiend houden
  - Vervangt `py main.py extended` in `Volledig Dashboard.bat`

### Gewijzigd
- `agents/agent4_notifier.py`: `open_in_browser(use_server=True)` optie — start daemon-server en opent `http://localhost:...`
- `Volledig Dashboard.bat` op bureaublad: gebruikt nu `py main.py serve` (terminal-venster OPEN houden = server actief)

### Workflow
| Scenario | Commando | Server? |
|---|---|---|
| Snelle dagelijkse check | `Dagbriefing.bat` | Nee (statisch) |
| Volledig interactief dashboard | `Volledig Dashboard.bat` | Ja (blijft draaien) |
| Naam toevoegen zonder terminal | Watchlist-tab → formulier | Ja |
| Naam toevoegen via terminal | `py main.py add-watch TICKER "Naam" Sector` | Nee |

---

## v5.0 — 6 juni 2026
**Kwartaalrapportage, valutablootstelling, nieuws sentiment, watchlist promotie-engine, gerealiseerde winst, watchlist dashboard-tab**

### Toegevoegd
- **Kwartaalrapportage** (`py main.py report` / `py main.py report Q2-2026`)
  - Agent 18 genereert standalone HTML "investor letter to yourself"
  - Inhoud: portfolio vs benchmark, best/worst performers, thesis scores, transacties in het kwartaal, journaalnotities, earnings volgend kwartaal
  - Auto-detectie huidig kwartaal; output in `output/reports/Q2-2026_rapport.html`

- **EUR/USD Valutablootstelling** (`py main.py currency`)
  - Agent 19 berekent exacte USD/EUR-splitsen (nu: 86.5% USD / 13.5% EUR)
  - Gevoeligheidstabel: EUR/USD +10% → portfolio EUR -7.9% (-€9.149)
  - Correlatie EUR/USD vs portfoliowaarde uit portfolio_history
  - Nieuw **Valuta**-tabblad in dashboard met barcharts en gevoeligheidstabel

- **Nieuws sentiment tagger** (agent1 update)
  - Elke nieuwskop krijgt automatisch `sentiment: positief/neutraal/negatief`
  - Keyword-gebaseerd: geen AI-API nodig (zie `NEWS_POSITIVE_KEYWORDS` / `NEWS_NEGATIVE_KEYWORDS` in config.py)
  - Kleurgecodeerde pijltjes in Nieuws-tab: ▲ groen, ▼ rood, — neutraal

- **Watchlist promotie-engine** (agent12 update)
  - `entry` criteria per watchlist-naam in config.py: `max_price`, `min_score`, `target_weight_pct`
  - Agent12 controleert na elke screener-run of criteria voldaan zijn
  - `py main.py watchlist-ready` — toont namen die klaar zijn voor instap
  - Banner in Watchlist-tab als criteria voldaan

- **Watchlist dashboard-tab** (agent7 update)
  - Geintegreerde Watchlist-tab met scores, oordelen en instap-status van alle namen
  - Klikbare kaarten naar volledige doorlichting-rapporten
  - "Naam toevoegen" sectie met kant-en-klare CLI-commando's

- **Naam toevoegen aan watchlist** (`py main.py add-watch TICKER "Naam" Sector PEER1 PEER2`)
  - Schrijft naar `data/watchlist_extra.json` (naast config.py WATCHLIST)
  - Beide worden gecombineerd bij elke watchlist-run
  - `py main.py remove-watch TICKER` verwijdert uit extra bestand
  - Geen config.py-aanpassing nodig

- **Gerealiseerde winst per jaar** (`py main.py gains` / `py main.py gains 2026`)
  - Leest uit transactions.json, toont per verkoop: prijs, kostprijs, winst/verlies
  - Waarschuwing bij >26 transacties/jaar (Box 1 risico)
  - Totaaloverzicht gerealiseerd per kalenderjaar

### Gewijzigd
- `config.py`: `WATCHLIST` uitgebreid met `entry` criteria voor 9 van 14 namen; `NEWS_POSITIVE_KEYWORDS` + `NEWS_NEGATIVE_KEYWORDS` toegevoegd
- `agents/agent1_data_collector.py`: `score_sentiment()` functie; sentiment-veld aan elk nieuwsartikel
- `agents/agent12_watchlist_screener.py`: `load_all_watchlist()`, `check_entry_criteria()`, `WATCHLIST_EXTRA_FILE` support
- `agents/agent7_dashboard.py`: `currency_tab_html()`, `watchlist_tab_html()` functies; Valuta + Watchlist tabs; sentiment-kleuren in Nieuws-tab
- `main.py`: 7 nieuwe commands (`currency`, `report`, `gains`, `add-watch`, `remove-watch`, `watchlist-ready` + `include_currency` in pipeline)
- Dashboard nu **16 tabs**, 214 KB

### Nieuwe bestanden
| Bestand | Beschrijving |
|---|---|
| `agents/agent18_quarterly_report.py` | Kwartaalrapport generator |
| `agents/agent19_currency.py` | EUR/USD blootstelling analyse |
| `data/watchlist_extra.json` | Dynamisch toegevoegde watchlist-namen (via add-watch) |
| `data/currency.json` | Valuta-analyse output |
| `output/reports/Q2-2026_rapport.html` | Kwartaalrapport (voorbeeld) |

---

## v4.0 — 6 juni 2026
**Koersdoel-tracker, transacties, scheduler, implied growth, sector concentratie**

### Toegevoegd
- **Koersdoel-tracker** (agent2 + dashboard Overzicht)
  - Agent 2 controleert nu ook bovenkant: BULL TARGET / BASE TARGET / NADERT BASE alerts
  - Progressiebalk per positie op Overzicht-tab: kostprijs → bear → base → bull
  - Blauw informatiesignaal in banner als koersdoel bereikt of nabij

- **Transactiehistorie** (`py main.py buy` / `py main.py sell`)
  - `py main.py buy NVDA 10 205.50 "notitie"` → herberekent gewogen gemiddelde kostprijs
  - `py main.py sell TSM 5 420.00` → berekent gerealiseerde winst/verlies
  - Beide updaten config.py (shares + cost_basis) én schrijven naar `data/transactions.json`
  - `py main.py transactions` → overzicht van alle transacties
  - Transactielog zichtbaar in dashboard Journaal-tab

- **Windows Task Scheduler** (`tools/setup_scheduler.bat`)
  - `tools/setup_scheduler.bat` → installeert twee Windows-taken (als Administrator uitvoeren):
    - `PortfolioMonitor_Dagbriefing`: elke werkdag 08:30 (snelle run)
    - `PortfolioMonitor_Extended`:    elke maandag 08:35 (volledige analyse)
  - `tools/remove_scheduler.bat` → verwijdert beide taken
  - `tools/list_scheduler.bat` → toont status van taken

- **Implied growth verdiscontering** (agent9 update)
  - `compute_fair_value()` berekent nu ook `implied_growth_pct`, `growth_premium_pct` en `implied_growth_label`
  - Methode: PEG=1 → implied_growth = forward P/E (in %)
  - Label: "Markt prijst ~X% EPS-groei in — Y% boven sectorgemiddelde"
  - Zichtbaar als subtext in elke waarderingskaart op de Waardering-tab

- **Sector Concentratie** (`py main.py sectors` → Agent 17)
  - Groepeert posities per sector op basis van `SECTOR_MAP` in config.py
  - Berekent sectorgewichten, gewogen rendement en Sector HHI
  - Interactieve donut-grafiek (Chart.js, lazy loaded) in nieuwe Sectoren-tab
  - Semiconductors = 63.8% van portfolio (HHI 0.440 — matig geconcentreerd)

### Gewijzigd
- `config.py`: `SECTOR_MAP` toegevoegd
- `agents/agent2_alert_checker.py`: `check_target_alerts()` toegevoegd; urgentie-labels ASCII-safe
- `agents/agent9_valuation.py`: `implied_growth_pct`, `growth_premium_pct`, `implied_growth_label` aan output
- `agents/agent7_dashboard.py`: 3 nieuwe functies (`target_progress_html`, `sector_tab_html`, `transactions_section_html`); Sectoren-tab + Transacties-sectie in Journaal; implied growth in Waardering; target-alerts banner op Overzicht
- `main.py`: 5 nieuwe commands (`sectors`, `buy`, `sell`, `transactions` + extended incl. sectors); `_do_transaction()` helper
- `Volledig Dashboard.bat`: bijgewerkt naar correcte omschrijving

### Bugfixes
- `main.py` note-command: `parse_known_args` ipv `parse_args` (extra args gaven fout)
- `main.py` dividends-print: `None`-waarden bij posities zonder dividend afgevangen

---

## v3.0 — 6 juni 2026
**Agents 13–15 + dashboard-uitbreiding**

### Toegevoegd
- **Agent 13 — Benchmark Vergelijking** (`py main.py benchmark`)
  - Portfolio rendement vs S&P 500, MSCI World (IWDA.AS in EUR), AEX, Nasdaq
  - Alpha-berekening per benchmark × periode (30d / 90d / 1j)
  - Performance attributie: bijdrage per positie aan totaalrendement (Brinson-methode)
  - Interactieve vergelijkingsgrafiek in dashboard (Chart.js, lazy-loaded)

- **Agent 14 — Dividend Tracker** (`py main.py dividends`)
  - Yield on cost per positie op basis van aankoopprijs
  - Geschat jaarinkomen in EUR (alle posities gecombineerd)
  - Ex-dividend datum tracking + urgentiewaarschuwingen (≤7 / ≤30 / ≤60 dagen)
  - Historische uitkeringsgeschiedenis per positie (laatste 8 kwartalen)

- **Agent 15 — Fiscaal Overzicht + Rebalancing** (`py main.py fiscal`)
  - Kostprijs, marktwaarde en ongerealiseerde winst per positie in EUR
  - Box 3 schatting 2025 (fictiefrendementmethode, 5.88% × 36%)
  - Rebalancing advies op basis van `TARGET_WEIGHTS` in config.py
  - EUR/USD-conversie automatisch uit meest recente snapshot

- **Journaal** (`py main.py note "tekst"` / `py main.py note TICKER "tekst"`)
  - Sla beleggingsnotities op in `data/journal.json`
  - Optioneel ticker-tag meegeven
  - Tonen via `py main.py journal`

- **5 nieuwe dashboard-tabs**: Benchmark | Dividenden | Fiscaal | Journaal | Nieuws
- **Pre-earnings banner**: waarschuwing op Overzicht-tab als earnings ≤7 dagen

### Gewijzigd
- `config.py`: `TARGET_WEIGHTS` en `BENCHMARKS` toegevoegd
- `agents/agent7_dashboard.py`: volledig herschreven — 13 tabs totaal, scrollbare tab-balk, pre-earnings banner
- `main.py`: 6 nieuwe CLI-commands (`benchmark`, `dividends`, `fiscal`, `note`, `journal` + uitgebreide `extended`)
- `main.py`: `parse_known_args` voor robuustere argument-parsing
- `extended`-pipeline: nu 15 agents (~2 minuten)
- Desktop bat-bestand `Volledig Dashboard.bat` bijgewerkt naar "alle 15 agents"

### Bugfixes
- `main.py` dividends-print: `None`-formattering bij posities zonder dividend afgevangen
- `main.py` dividends-print: `d.get(..., '—')` verving door expliciete `None`-check

---

## v2.1 — juni 2026
**Alert zones bijgewerkt**

- `ALERT_ZONES` in `config.py` bijgewerkt naar realistische dip-levels op basis van koersen begin juni 2026:
  - NVDA $183–188 (was lager), TSM $375–385, MU $750–780, ISRG $385–395
  - APH $124–128, V $295–305, CW $655–670, ASRNL.AS €57–59

---

## v2.0 — juni 2026
**Agents 8–12 + desktop shortcuts**

### Toegevoegd
- **Agent 8 — Peer Vergelijking** (`py main.py peers`)
  - Portfolio-aandeel vs 2–3 sectorgenoten op 7 fundamentele metrics
  - Gewogen peer score 0–100 met verdicts

- **Agent 9 — Reële Waardeschatting** (`py main.py valuation`)
  - Twee-model fair value: Model A (forward EPS × sector P/E, 60%) + PEG-1 (40%)
  - Margin of safety zones: Aantrekkelijk / Redelijk / Fair / Licht duur / Overgewaardeerd

- **Agent 10 — Macro Correlatie** (`py main.py correlation`)
  - Pearson correlatiematrix posities × macro-factoren (90 dagen)
  - Portfolio beta per factor via OLS-regressie
  - Concentratie HHI (pseudo-diversificatie-score)

- **Agent 11 — Scenario Analyse** (`py main.py scenarios`)
  - 5 macro-shockscenario's: Recessievrees, Dollar Rally, Inflatiegolf, Zachte Landing, Tarieven-escalatie
  - Impact in EUR en % per scenario, best/worst positie per scenario

- **Agent 12 — Watchlist Screener** (`py main.py watchlist` / `py main.py screen TICKER`)
  - 14 namen in watchlist (ETN, GEV, ZETA, FTNT, PLTR, NOW, AXON, STX, COHR, PLAB, GOOGL, …)
  - Kluis-code doorlichting: thesis-checks, waardering, peer ranking, groeitrajectorie, technische positie
  - Per naam een HTML-rapport + overzicht.html
  - `screen TICKER` werkt ook voor namen buiten de watchlist

- **4 desktop .bat bestanden**: Dagbriefing, Volledig Dashboard, Doorlicht Watchlist, Alerts Check
- `config.py`: `PEER_MAP`, `PEER_METRICS`, `PEER_METRIC_WEIGHTS`, `SECTOR_PE`, `SCENARIOS`, `WATCHLIST`, `GENERIC_THESIS_CHECKS`

### Bugfixes (tijdens sessie)
- yf.download() voor enkelticker retourneert andere kolomstructuur → `yf.Ticker.history()` voor macro
- numpy bool niet JSON-serialiseerbaar → `bool()` + `float()` expliciete conversie (agent 6)
- Unicode `─` niet encodeerbaar op Windows cp1252 → vervangen door ASCII dashes
- agent12: `from agents.agent9_valuation import _zone as mos_zone` (niet `mos_zone` direct)
- agent12: PEER_METRICS zijn tuples `(yf_key, label, direction)`, niet dicts → expliciete unpacking
- agent12: peer_score berekening: `passed_w / total_w` (percentile al 0–100, niet opnieuw × 100)

---

## v1.0 — mei/juni 2026
**Eerste versie — Agents 1–7**

### Toegevoegd
- **Agent 1 — Data Collector**: yfinance koersen + macro (EUR/USD, VIX, S&P 500, WTI, AEX, Nasdaq) + Google News RSS
- **Agent 2 — Alert Checker**: prijszone-alerts per positie op basis van `ALERT_ZONES`
- **Agent 3 — Dagbriefing HTML**: pure Python HTML-generator, geen externe API
- **Agent 4 — Notifier**: browser openen + e-mail optioneel (SMTP)
- **Agent 5 — Thesis Thermometer**: gewogen score per positie op `THESIS_RULES`
- **Agent 6 — Earnings Kalender**: beat-analyse + komende earnings ≤45 dagen
- **Agent 7 — Dashboard**: interactief Chart.js dashboard, 8 tabs, portfolio-geschiedenis (90 dagen)

### Posities
| Ticker    | Aandelen | Kostprijs | Valuta |
|-----------|----------|-----------|--------|
| NVDA      | 156      | $153.00   | USD    |
| TSM       | 102      | $260.00   | USD    |
| MU        | 13       | $373.00   | USD    |
| ISRG      | 24       | $423.55   | USD    |
| APH       | 30       | $121.66   | USD    |
| V         | 34       | $314.50   | USD    |
| ASRNL.AS  | 249      | €53.649   | EUR    |
| CW        | 7        | $734.545  | USD    |

### Architectuur
- Pure Python 3.14 (`py` launcher op Windows)
- yfinance voor marktdata + fundamentals
- numpy voor correlatiematrix + OLS-regressie
- Chart.js (CDN) voor interactieve grafieken
- JSON als database (geen SQL, geen externe opslag)
- Protanopia-veilig kleurenpalet: blauw positief, oranje caution, rood risico
- Donker thema (#0e0f16 / #12131a / #1a1b24)

---

## Roadmap (ideeën, nog niet gebouwd)
- [ ] Automatische Windows Task Scheduler instellen voor dagelijkse 08:30 run
- [ ] Portefeuille uitbreiden: nieuwe positie toevoegen in POSITIONS + THESIS_RULES + ALERT_ZONES
- [ ] Exporteer journaal naar PDF / Excel voor belastingadviseur
- [ ] E-mail alerts voor ex-dividend datums (agent 14 → agent 4 koppeling)
- [ ] Koersdoel tracker: noteer wanneer een positie de base/bull target bereikt
- [ ] Backtest rebalancing: wat zou het portfolio waard zijn geweest met strikte TARGET_WEIGHTS?
